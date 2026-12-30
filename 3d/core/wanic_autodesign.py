# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ออกแบบอัตโนมัติจนผ่านทุกชิ้นส่วน (หลังคา → เสาเข็ม).

The rules the owner set:

* ฐานรากไม่จำเป็นต้องเท่ากันทุกฐาน — every footing is sized for its own
  load on the allowable soil pressure (or its piles), then the sizes are
  grouped into a few marks F1, F2, … (smallest first) so the site builds a
  handful of types, never one oversized type everywhere.
* คานคอดิน ตอม่อ และเสาชั้น 1 มีหน้าตัดเท่ากัน — one section for the
  ground-floor columns and the stumps (the ground beams as wide as they
  are); the steel differs with the load: the points are grouped into
  marks C1, C2 … / PC1, PC2 … by the bars they need.
* Nothing is reported as passing until a fresh analysis says so: the
  changes are applied, the building analysed again, and repeated until no
  member fails (or nothing more can be changed — then what still fails is
  reported, never hidden).
"""
from __future__ import annotations

import copy
import math

from core import wanic_calc as C
from core import wanic_rc as R

SIDE_STEP = 0.10                     # footing sides in 10 cm steps
MIN_SIDE = 0.80
MAX_GROUPS = 4                       # a few footing / column types, not one per point
BARS = [(n, d) for d in (12, 16, 20, 25) for n in (4, 6, 8, 10, 12)]
RHO_MAX = 0.04                       # ACI 10.9.1 (ρ ≤ 8 %, ≤ 4 % for laps — the economical limit)
SECTION_STEP = 0.05
#: review 29 Dec (a 42 m² one-storey house with 12-DB12 / 4-DB25 in 25×25 columns, 2.5 t of bars): the bars stay in
#: the economical range — ρ ≤ 2.5 % and a bar no thicker than about 1/12 of the section (25 cm → DB20) — before
#: the section grows 5 cm; ρ ≤ 4 % (RHO_MAX) only when a bigger section cannot pass either
RHO_ECON = RHO_MAX            # the owner 16 Dec: more bars first (to 4 %), then 5 cm larger


def _econ(b: float, n: int, d: int) -> bool:
    As_ = n * math.pi * (d / 10) ** 2 / 4
    return As_ <= RHO_ECON * b * b * 1e4 + 1e-9 and d <= b * 1000 / 12 + 1e-9


def _node(x, y):
    from core import wanic_building as B
    return B.node_key(x, y)


def _assign(data, x, y, role, mark):
    a = data.setdefault("assign", {})
    rec = dict(a.get(_node(x, y)) or {})
    rec[role] = mark
    a[_node(x, y)] = rec


def _groups(values: list, limit: int = MAX_GROUPS) -> list:
    """Distinct values, merged upward until at most ``limit`` remain."""
    vals = sorted(set(values))
    while len(vals) > limit:
        gaps = [(vals[i + 1] - vals[i], i) for i in range(len(vals) - 1)]
        _g, i = min(gaps)
        del vals[i]                                     # the smaller one joins the larger
    return vals


# -- footings ----------------------------------------------------------------------------------

def footing_side(P_service: float, qa_t: float, depth: float, conc: float = 2400.0, t_min: float = 0.0,
                 col_b: float = 0.2) -> tuple:
    """(side, thickness) of a square footing that carries ``P_service`` kg on
    ``qa_t`` t/m² with its own weight and the soil on it (1.8 t/m³, the ``col_b`` stump taken out), never
    thinner than ``t_min`` (the thickness the fix keeps)."""
    side = MIN_SIDE
    for _ in range(60):
        t = max(0.30, float(t_min or 0.0), math.ceil(max(0.25, side / 5) * 20) / 20)
        soil = max(side * side - col_b * col_b, 0.0) * max(depth - t, 0.0) * 1800.0   # as wanic_calc.analyse
        q = (P_service + side * side * t * conc + soil) / (side * side)
        if q <= qa_t * 1000.0 + 1e-6:
            return round(side, 2), t
        side = round(side + SIDE_STEP, 2)
    return round(side, 2), t


def design_pile_footings(data, res) -> list:
    """ฐานรากบนเสาเข็ม: every footing gets the piles its load needs (its cap's own weight
    in), the cap sized for them; grouped into F1.. by pile count and pile type. The I pile
    P1 first; more than 6 of them → the longer P2 (owner, 27 Nov: 3 storeys up on I piles)."""
    from core import wanic_building as B
    from core import wanic_pile as PL
    data["combined_footings"] = []
    E = B.elements(data)
    lib = B.library_of(data)
    b_ = res["basis"]
    D_, _L = C.factors(b_)
    loads = dict(res["columns"])
    base = dict(lib.get("F1") or {})
    types = PL.types_of(data, b_)
    conc = b_["concrete"]
    dep0 = float(base.get("depth") or 1.5)
    cb0 = float((lib.get("PC1") or {}).get("b", 0.2))
    need = {}
    for f in E["footings"]:
        k = (round(f["x"], 3), round(f["y"], 3))
        P = loads.get(k, 0.0) / D_
        for pt in ("P1", "P2"):
            cap = PL.capacity(types[pt])
            qa = cap["Qa"] * 1000.0
            n = 1
            for _ in range(12):
                sz = B.pile_cap_size(n, cap["b"])
                # the backfill over the cap too (owner 15 Dec «ทำ»: the calc counts it, so does the design)
                total = (P + sz["w"] * sz["l"] * sz["t"] * conc
                         + max(sz["w"] * sz["l"] - cb0 * cb0, 0.0) * max(dep0 - sz["t"], 0.0) * 1800.0)
                n2 = max(1, math.ceil(total / qa - 1e-9)) if qa > 0 else 99
                if n2 <= n and n >= 2 and qa > 0:
                    # กฎกระทรวงฐานราก 2566 ข้อ 28: one pile 75 mm off — the most loaded pile ≤ 1.10 × its
                    # safe load, as the calculation checks it; else one pile more
                    pts_ = B.pile_points({"w": sz["w"], "l": sz["l"], "piles": n, "pile_b": cap["b"],
                                          "pile_e": sz["e"]}, 0.0, 0.0)
                    if total / n * (1.0 + C.pile_offset_over(pts_, 0.075)) > 1.10 * qa + 1e-6:
                        n2 = n + 1
                if n2 <= n:
                    break
                n = n2
            if n <= 6 or pt == "P2":
                break
        P = P - float((res.get("up_delta") or {}).get(k, 0.0)) / D_      # the continuous beam's real pull
        if P < 0:                       # the column pulls up (15 Dec): cap + soil + piles hold 1.5 × T
            dep_ = float(base.get("depth") or 1.5)
            cb = float((lib.get("PC1") or {}).get("b", 0.2))
            while n < 9:
                sz = B.pile_cap_size(n, cap["b"])
                hold = (sz["w"] * sz["l"] * sz["t"] * conc
                        + max(sz["w"] * sz["l"] - cb * cb, 0.0) * max(dep_ - sz["t"], 0.0) * 1800.0
                        + C.pile_weight({"piles": n, "pile": pt}, data, b_))
                if hold >= -1.5 * P:
                    break
                n += 1
        need[(f["x"], f["y"])] = (min(n, 9), pt, B.pile_cap_size(min(n, 9), cap["b"]))
    if not need:
        return []
    if (data or {}).get("footing_one_size"):              # one pile cap for the whole building: the worst
        n1, pt1, _sz = max(need.values(), key=lambda v: (v[1], v[0]))
        need = {k: (n1, pt1, B.pile_cap_size(n1, PL.capacity(types[pt1])["b"])) for k in need}
    kinds = sorted({(n, pt) for n, pt, _sz in need.values()}, key=lambda t: (t[1], t[0]))
    new_lib = dict(data.get("library") or {})
    for old in [m for m, v in lib.items() if v.get("kind") == "footing" and m != "F1"]:
        new_lib.pop(old, None)
    marks = {}
    for i, (n, pt) in enumerate(kinds, 1):
        sz = next(sz for nn, p_, sz in need.values() if (nn, p_) == (n, pt))
        mark = f"F{i}"
        spec = {**base, **({} if mark == "F1" else (new_lib.get(mark) or {}))}
        if (spec.get("w"), spec.get("l"), spec.get("piles")) != (sz["w"], sz["l"], n):
            # a new cap size starts from the standard mesh — bars an earlier round tightened for another
            # (bigger, spread) footing are not carried over (22 Dec: every cap was DB16@0.085);
            # footing_bars then gives it what its own calculation needs
            spec["bars"] = B.DEFAULT_LIB["F1"]["bars"]
            spec.pop("bars_y", None)
        new_lib[mark] = {**spec, "kind": "footing",
                         "w": sz["w"], "l": sz["l"], "t": sz["t"], "piles": n, "pile": pt, "pile_e": round(sz["e"], 3)}
        marks[(n, pt)] = mark
    data["library"] = new_lib
    counts = {}
    for (x, y), (n, pt, _sz) in need.items():
        _assign(data, x, y, "F", marks[(n, pt)])
        counts[marks[(n, pt)]] = counts.get(marks[(n, pt)], 0) + 1
    out = [f"{m} (ขั้น 2 ฐานรากบนเสาเข็ม): เข็ม {pt} {n} ต้น · ฐาน {new_lib[m]['w']:.2f}×{new_lib[m]['l']:.2f} ม. "
           f"หนา {new_lib[m]['t']:.2f} ม. · {counts.get(m, 0)} ฐาน" for (n, pt), m in sorted(marks.items(),
                                                                                      key=lambda t: t[1])]
    return out + _combine_piles(data, need, loads, D_, b_, types)


def _combine_piles(data, need, loads, D_, b_, types) -> list:
    """ค3 (owner, 3 Dec «ฐานรากร่วมบนเสาเข็ม»): two pile caps that overlap (or stand < 10 cm apart) on a grid
    line become one cap on the piles both loads need — CF1.. in ``data["combined_footings"]``."""
    from core import wanic_building as B
    from core import wanic_combined as CF
    from core import wanic_pile as PL
    sq = {(round(x, 3), round(y, 3)): (float(sz["w"]), float(sz["l"])) for (x, y), (_n, _pt, sz) in need.items()}
    hits, notes = CF.pairs(sq)
    many = CF.multi(sq)
    if not hits and not many:
        return [f"F (ฐานรากบนเสาเข็ม): {t}" for t in notes]
    lib = B.library_of(data)
    E = B.elements(data)
    stumps = {(round(st["x"], 3), round(st["y"], 3)): float((lib.get(st["mark"]) or {}).get("b", 0.2))
              for st in E["stumps"]}
    new_lib = dict(data.get("library") or {})
    cfs, lines, kinds = [], [], {}
    by_key = {(round(x, 3), round(y, 3)): v for (x, y), v in need.items()}
    for a, b2 in hits:
        pt = "P2" if "P2" in (by_key[a][1], by_key[b2][1]) else "P1"
        cap = PL.capacity(types[pt])
        res_ = CF.design_piles(a, b2, loads.get(a, 0.0), loads.get(b2, 0.0), D_, stumps.get(a, 0.2),
                               stumps.get(b2, 0.2), float(cap["b"]), cap["Qa"] * 1000.0, b_["concrete"],
                               float(b_.get("fc", 240) or 240), float(b_.get("fy_db", 4000) or 4000),
                               sq[a][0 if abs(a[1] - b2[1]) < 1e-6 else 1] / 2,
                               sq[b2][0 if abs(a[1] - b2[1]) < 1e-6 else 1] / 2,
                               depth=float((lib.get("F1") or {}).get("depth") or 1.5))
        # alike caps share a mark, as the spread combined footings do (pile_xy is about the cap's centre)
        key = (pt, res_["w"], res_["l"], res_["t"], res_["bars"], res_["bars_y"], res_["top"],
               tuple(tuple(round(v, 3) for v in p_) for p_ in res_["pile_xy"]))
        mark = kinds.setdefault(key, f"CF{len(kinds) + 1}")
        base = dict(lib.get("F1") or {})
        new_lib[mark] = {**base, "kind": "footing", "w": res_["w"], "l": res_["l"], "t": res_["t"],
                         "piles": res_["piles"], "pile": pt, "pile_xy": res_["pile_xy"],
                         "bars": res_["bars"], "bars_y": res_["bars_y"], "top": res_["top"]}
        new_lib[mark].pop("pile_e", None)
        cfs.append({"mark": mark, "nodes": [list(a), list(b2)], "cx": res_["cx"], "cy": res_["cy"]})
        lines.append(f"{mark} (ฐานรากร่วมบนเสาเข็ม) เสา ({a[0]:.2f}, {a[1]:.2f}) + ({b2[0]:.2f}, {b2[1]:.2f}): "
                     + " · ".join(res_["notes"]))
    # three columns or more whose caps touch (owner, 24 Dec): one cap on a pile grid under them all
    runs = []
    for g0 in many:                                   # a long row: footings of a few columns each
        parts = CF.split(g0, [stumps.get(k, 0.2) for k in g0])
        runs += [(g, None if len(parts) == 1 else
                  (0 if max(p_[0] for p_ in g0) - min(p_[0] for p_ in g0) >= max(p_[1] for p_ in g0) - min(p_[1] for p_ in g0)
                   else 1)) for g in parts]
    for g, hold in runs:
        pt = "P2" if any(by_key[k][1] == "P2" for k in g) else "P1"
        cap = PL.capacity(types[pt])
        res_ = CF.design_group(g, [loads.get(k, 0.0) for k in g], D_, [stumps.get(k, 0.2) for k in g],
                               cap["Qa"] * 1000.0, piles=True, pile_b=float(cap["b"]), conc=b_["concrete"],
                               fc=float(b_.get("fc", 240) or 240), fy=float(b_.get("fy_db", 4000) or 4000),
                               depth=float((lib.get("F1") or {}).get("depth") or 1.5), hold=hold)
        key = (pt, res_["w"], res_["l"], res_["t"], res_["bars"], res_["bars_y"], res_["top"],
               tuple(tuple(round(v, 3) for v in p_) for p_ in res_["pile_xy"]), len(g))
        mark = kinds.setdefault(key, f"CF{len(kinds) + 1}")
        base = dict(lib.get("F1") or {})
        new_lib[mark] = {**base, "kind": "footing", "w": res_["w"], "l": res_["l"], "t": res_["t"],
                         "piles": res_["piles"], "pile": pt, "pile_xy": res_["pile_xy"],
                         "bars": res_["bars"], "bars_y": res_["bars_y"], "top": res_["top"], "group": len(g)}
        new_lib[mark].pop("pile_e", None)
        cfs.append({"mark": mark, "nodes": [list(k) for k in g], "cx": res_["cx"], "cy": res_["cy"]})
        lines.append(f"{mark} (ฐานรากร่วมหลายเสาบนเสาเข็ม) เสา " + " + ".join(f"({k[0]:.2f}, {k[1]:.2f})" for k in g)
                     + ": " + " · ".join(res_["notes"]))
    data["library"] = new_lib
    data["combined_footings"] = cfs
    return lines + [f"F (ฐานรากบนเสาเข็ม): {t}" for t in notes]


def design_footings(data, res) -> list:
    """Size every footing for its load — spread footings or footings on piles as the job is
    set (``B.foundation_mode``) — and group them into F1.. ; returns the lines that say
    what changed."""
    from core import wanic_building as B
    if B.foundation_mode(data) == "pile":
        return design_pile_footings(data, res)
    had_cf = bool(data.get("combined_footings"))
    data["combined_footings"] = []                         # re-decided below from the single sizes
    E = B.elements(data)
    lib = B.library_of(data)
    b_ = res["basis"]
    D_, _L = C.factors(b_)
    loads = dict(res["columns"])
    base = dict(lib.get("F1") or {})
    if int(base.get("piles") or 0) and str((data or {}).get("foundation") or "auto") not in ("spread", "auto"):
        if had_cf:                                         # piles set by hand: the advice handles them
            data["combined_footings"] = []
        return []
    base.update(piles=0)                                  # ฐานแผ่: no piles under any footing
    base.pop("pile_e", None)
    need = {}
    for f in E["footings"]:
        k = (round(f["x"], 3), round(f["y"], 3))
        P = loads.get(k, 0.0) / D_
        sp = lib.get(f["mark"], base)
        dep_ = float(sp.get("depth") or base.get("depth") or 1.5)
        side_, t_ = footing_side(P, b_["soil"], dep_, b_["concrete"])
        Pp = P - float((res.get("up_delta") or {}).get(k, 0.0)) / D_      # the continuous beam's real pull
        if Pp < 0:                                         # the column pulls up (15 Dec): weight holds 1.5 × T
            cb = float((lib.get("PC1") or {}).get("b", 0.2))
            while side_ < 6.0 and (side_ * side_ * t_ * b_["concrete"]
                                   + max(side_ * side_ - cb * cb, 0.0) * max(dep_ - t_, 0.0) * 1800.0) < -1.5 * Pp:
                side_ = round(side_ + 0.10, 2)
        side_ = max(side_, float((data.get("_lat_foot") or {}).get(f"{k[0]},{k[1]}", 0.0)))  # the sway's (lateral_fix)
        need[(f["x"], f["y"])] = (side_, t_)
    if not need:
        return []
    if str((data or {}).get("foundation") or "auto") == "auto" and \
            B.crowd_needs_piles({k: s for k, (s, _t) in need.items()}):
        # the owner (30 Nov): spread footings that crowd each other → I piles, whatever the storeys
        data["foundation_auto"] = "pile"
        data["combined_footings"] = []
        lines = design_pile_footings(data, res)
        return [f"F (ฐานราก): ฐานแผ่ที่ดินรับได้ชิดกันต่อเนื่องหลายฐาน (เว้นไม่ถึง {B.CROWD_GAP:.2f} ม.) — "
                "ใช้ฐานรากบนเสาเข็มตัวไอ (ชิดกันเพียงคู่เดียว = ฐานรากร่วม)"] + lines
    if str((data or {}).get("foundation") or "auto") == "auto":
        data["foundation_auto"] = "spread"
    sizes = _groups([s for s, _t in need.values()])
    if (data or {}).get("footing_one_size"):              # QuickDesign «ใช้ฐานราก F… เท่านั้น»: one mark for all
        sizes = [max(sizes)]
    new_lib = dict(data.get("library") or {})
    for old in [m for m, v in lib.items() if v.get("kind") == "footing" and m != "F1"]:
        new_lib.pop(old, None)                            # regrouped from scratch
    marks = {}
    for i, side in enumerate(sizes, 1):
        t = max(t for s, t in need.values() if s <= side + 1e-9 and
                (i == 1 or s > sizes[i - 2] + 1e-9)) if any(s <= side for s, _ in need.values()) else 0.3
        mark = f"F{i}"
        new_lib[mark] = {**base, **(new_lib.get(mark) or {}), "kind": "footing", "w": side, "l": side,
                         "t": max(t, float((new_lib.get(mark) or {}).get("t", 0) if mark != "F1" else 0))}
        marks[side] = mark
    if (data or {}).get("foundation") == "spread":          # chosen: spread footings, no piles left
        for m_ in marks.values():
            new_lib[m_] = {k: v for k, v in new_lib[m_].items() if k not in ("pile_e", "pile")}
            new_lib[m_]["piles"] = 0
    data["library"] = new_lib
    for (x, y), (s, _t) in need.items():
        side = next(v for v in sizes if v >= s - 1e-9)
        _assign(data, x, y, "F", marks[side])
    counts = {}
    for (x, y), (s, _t) in need.items():
        m = marks[next(v for v in sizes if v >= s - 1e-9)]
        counts[m] = counts.get(m, 0) + 1
    cf_lines = _combine(data, need, sizes, marks, loads, D_, b_, base, counts)
    tight = footing_clashes(data, need, marks, sizes)
    if tight:
        what = "; ".join(tight[:3]) + (f" และอีก {len(tight) - 3} คู่" if len(tight) > 3 else "")
        if str((data or {}).get("foundation") or "auto") == "auto":
            # the owner (16 Dec): «การขยายฐานรากต้องไม่ชนกัน หากชนกัน หรือชิดกันมาก ให้ใช้เสาเข็มแทน»
            data["foundation_auto"] = "pile"
            data["combined_footings"] = []
            data["library"] = {k: v for k, v in data["library"].items()
                               if not (k.startswith("CF") and k[2:].isdigit())}
            return [f"F (ฐานราก): ขยายฐานรากแผ่แล้วชนหรือชิดกันเกินไป (เว้นไม่ถึง {B.CROWD_GAP:.2f} ม.: {what}) — "
                    "ใช้ฐานรากบนเสาเข็มแทน"] + design_pile_footings(data, res)
        cf_lines.append(f"F (ฐานราก): ฐานรากแผ่ชนหรือชิดกันเกินไป ({what}) — เลือกฐานแผ่ไว้ "
                        "ควรเปลี่ยนเป็นฐานรากบนเสาเข็ม")
    return [f"{m} (ขั้น 2 ฐานราก): กว้าง {side:.2f} × ยาว {side:.2f} ม. หนา {new_lib[m]['t']:.2f} ม. · {counts.get(m, 0)} ฐาน "
            f"(ดินรับ {b_['soil']:g} ตัน/ตร.ม.)" for side, m in sorted((s, m) for s, m in marks.items())
            if counts.get(m)] + cf_lines


def footing_clashes(data, need, marks, sizes) -> list:
    """The footings as laid after the sizing and the combining — each single square footing on its column,
    each combined one (``data["combined_footings"]``) its w × l round its centre — the pairs whose clear
    distance is under ``B.CROWD_GAP`` in both directions (they touch, overlap or crowd). Returns words."""
    from core import wanic_building as B
    lib = data.get("library") or {}
    rects = []
    inside = set()
    for cf in data.get("combined_footings") or []:
        sp = lib.get(cf["mark"]) or {}
        rects.append((cf["mark"], float(cf["cx"]), float(cf["cy"]), float(sp.get("w") or 0), float(sp.get("l") or 0)))
        inside |= {(round(n_[0], 3), round(n_[1], 3)) for n_ in cf["nodes"]}
    for (x, y), (s_, _t) in need.items():
        if (round(x, 3), round(y, 3)) in inside:
            continue
        side = next(v for v in sizes if v >= s_ - 1e-9)
        rects.append((marks[side], float(x), float(y), side, side))
    out = []
    for i, (ma, xa, ya, wa, la) in enumerate(rects):
        for mb, xb, yb, wb, lb in rects[i + 1:]:
            gx = abs(xa - xb) - (wa + wb) / 2
            gy = abs(ya - yb) - (la + lb) / 2
            if gx < B.CROWD_GAP - 1e-6 and gy < B.CROWD_GAP - 1e-6:
                out.append(f"{ma} ({xa:.2f}, {ya:.2f}) กับ {mb} ({xb:.2f}, {yb:.2f}) ห่าง {max(gx, gy, 0.0):.2f} ม.")
    return out


#: the least spacing of a footing's mesh before a bigger bar is used (owner 30 Dec: DB12@0.08 / @0.09 — too close
#: to tie and to pour; the next bar at ≥ 0.10 m, the same steel spread evenly)
FOOT_S_MIN = 0.10
FOOTING_SPARE_BARS = 2          # the owner (30 Nov): «ต้องการ 19 เส้น … เพิ่มอีก 2 เส้น เป็น 21 เส้น ทุกฐาน»


def footing_bars(data, res) -> list:
    """The mesh of every footing mark at a spacing that gives at least the bars the
    calculation needs plus ``FOOTING_SPARE_BARS`` (the worst footing of the mark decides),
    never wider than the spacing it has. Returns what changed."""
    from core import wanic_building as B
    from core import wanic_calc_cards as CC
    try:
        rows = CC.footing_rows(res, data, critical=True)
    except Exception:                                # noqa: BLE001 - the footings keep their bars
        return []
    lib = B.library_of(data)
    new_lib = dict(data.get("library") or {})
    out = []
    for r in rows:
        bar = r.get("bar")
        if not bar or not bar.s:
            continue
        want = int(r.get("need") or 0) + FOOTING_SPARE_BARS
        wide = min(r["w"], r["l"]) if not r.get("nodes") else min(r["w"], r["l"])
        if R.mesh_count(wide, bar.s) >= want:
            continue
        clear = max(wide - 2 * R.COVER["footing"], 0.0)
        s_ = math.floor(clear / max(want - 1, 1) * 200) / 200          # 5 mm steps, down
        d_ = bar.d
        if s_ < FOOT_S_MIN:                                         # too tight to tie and pour: a bigger bar
            for d2 in (12, 16, 20, 25):
                if d2 <= d_:
                    continue
                area2 = math.pi * (d2 / 20) ** 2
                n2 = math.ceil(r["As"] / area2) + FOOTING_SPARE_BARS
                s2 = math.floor(clear / max(n2 - 1, 1) * 200) / 200
                if s2 >= FOOT_S_MIN:
                    d_, s_, want = d2, s2, n2
                    break
            else:                       # none fits that many: the largest bar at the least spacing (20 Dec,
                d_ = max(d_, 25)        # a 0.65 m wide combined footing stayed on DB12@0.075 short of its steel)
            s_ = max(s_, 0.075)
        sp = dict(new_lib.get(r["mark"]) or lib.get(r["mark"]) or {})
        old = sp.get("bars")
        sp["bars"] = f"{bar.kind}{d_}@{s_:.3f}".rstrip("0").rstrip(".")
        if sp.get("bars_y"):
            sp["bars_y"] = sp["bars"]
        new_lib[r["mark"]] = sp
        need_now = want - FOOTING_SPARE_BARS              # in the bar it now has (a bigger bar needs fewer)
        out.append(f"{r['mark']} (เหล็กฐานราก): {old} → {sp['bars']} · {R.mesh_count(wide, s_)} เส้น "
                   f"(ต้องการ {need_now} + สำรอง {FOOTING_SPARE_BARS} เส้น"
                   + (f" · เทียบ {bar.kind}{bar.d} {r.get('need', 0)} เส้น" if d_ != bar.d else "") + ")")
    if out:
        data["library"] = new_lib
    return out


def detail_fix(data) -> list:
    """The detailing checks of «เหล็กเสริม/BOQ» (:func:`core.wanic_rc.check_library`) passed too, not only the
    calculation (owner 23 Dec: step 8 said «PC1 ไม่ผ่าน» while «แก้ไขให้ผ่าน» said nothing was left — 12-DB12 in a
    25×25 stump, 3.7 cm between the bars; a 0.50 m cap under its 0.0018bt mesh). Per failing mark in use:
    a column/stump the same steel in fewer, larger bars, else a section 5 cm larger; a footing the mesh closer,
    else the next bar size. Returns what changed."""
    from core import wanic_building as B
    E = B.elements(data)
    used = {e.get("mark") for key in ("footings", "stumps", "columns", "beams", "slabs") for e in E.get(key, [])}
    lib = E["lib"]
    new_lib = dict(data.get("library") or {})
    out = []
    for mark in sorted(m for m in used if m in lib):
        sp = dict(new_lib.get(mark) or lib[mark])
        if R.check(mark, sp).ok:
            continue
        kind = sp.get("kind")
        old = dict(sp)
        if kind in ("column", "stump"):
            main = R.parse_bar(sp.get("main"))
            area = main.n * main.area if main and main.n else 0.0
            best = None
            for d_ in (12, 16, 20, 25, 28):
                for n_ in (4, 6, 8, 10, 12, 16):
                    a_ = n_ * math.pi * (d_ / 20) ** 2
                    if a_ + 1e-9 < area:
                        continue
                    t_ = dict(sp, main=f"{n_}-DB{d_}")
                    if R.check(mark, t_).ok and (best is None or a_ < best[0]):
                        best = (a_, t_)
            if best is None:
                t_ = dict(sp)
                for _k in range(4):
                    t_["b"] = round(float(t_.get("b", 0.2)) + 0.05, 2)
                    t_["h"] = round(float(t_.get("h", 0.2)) + 0.05, 2)
                    if R.check(mark, t_).ok:
                        best = (0.0, t_)
                        break
            if best is None:
                continue
            sp = best[1]
            word = (f"เหล็กยืน {old.get('main')} → {sp.get('main')}" if sp.get("main") != old.get("main") else
                    f"หน้าตัด {float(old.get('b', 0)):.2f}×{float(old.get('h', 0)):.2f} → "
                    f"{float(sp['b']):.2f}×{float(sp['h']):.2f} ม.")
        elif kind == "footing":
            bar = R.parse_bar(sp.get("bars") or "DB12@0.15")
            if not bar or not bar.s:
                continue
            found = None
            for d_ in sorted({bar.d, 12, 16, 20, 25}):
                if d_ < bar.d:
                    continue
                s_ = bar.s if d_ > bar.d else bar.s - 0.025
                while s_ >= 0.075 - 1e-9:
                    t_ = dict(sp, bars=f"{bar.kind}{d_}@{s_:.3f}".rstrip("0").rstrip("."))
                    if sp.get("bars_y"):
                        t_["bars_y"] = t_["bars"]
                    if R.check(mark, t_).ok:
                        found = t_
                        break
                    s_ = round(s_ - 0.025, 3)
                if found:
                    break
            if not found:
                continue
            sp = found
            word = f"เหล็กตะแกรง {old.get('bars')} → {sp['bars']}"
        else:
            continue
        new_lib[mark] = sp
        out.append(f"{mark} (รายละเอียดเหล็กเสริม): {word} — " +
                   "; ".join(c.text for c in R.check(mark, old).checks if not c.ok))
    if out:
        data["library"] = new_lib
    return out


def detail_failing(data) -> list:
    """The marks in use that fail the detailing checks of step 8 (:func:`core.wanic_rc.check_library`)."""
    from core import wanic_building as B
    E = B.elements(data)
    used = {e.get("mark") for key in ("footings", "stumps", "columns", "beams", "slabs") for e in E.get(key, [])}
    return sorted(m for m, r in R.check_library(E["lib"]).items() if m in used and not r.ok)


def fire_sizes(data) -> list:
    """The slabs and columns up to the least size of their fire rating
    (ประกาศ มท. 2567 ตาราง 17) — only when the building needs a rating."""
    from core import wanic_building as B
    from core import wanic_fire as FI
    lib = dict(data.get("library") or {})
    full = B.library_of(data)
    out = []
    for grp, mark, f_, _w, need, _have, txt in FI.checks(data):
        if grp not in ("slab", "column", "cover"):
            continue
        sp = dict(lib.get(mark) or {})
        if grp == "cover":
            sp["cover"] = max(float(full[mark].get("cover") or 0), need / 1000)
        elif grp == "slab":
            sp["t"] = max(float(full[mark].get("t", 0.1)), need / 1000)
        else:
            for k in ("b", "h"):
                sp[k] = max(float(full[mark].get(k, 0.2)), need / 1000)
        lib[mark] = sp
        out.append(f"{mark} (ทนไฟ): {txt}")
    if out:
        data["library"] = lib
    return out


def _combine(data, need, sizes, marks, loads, D_, b_, base, counts) -> list:
    """ฐานรากร่วม (ข12): the single footings that would overlap become one
    footing under both columns (CF1 …, alike ones share a mark)."""
    from core import wanic_building as B
    from core import wanic_combined as CF
    side_of = {k: next(v for v in sizes if v >= s - 1e-9) for k, (s, _t) in need.items()}
    sq = {(round(x, 3), round(y, 3)): (sd, sd) for (x, y), sd in side_of.items()}
    found, notes = CF.pairs(sq)
    lib = B.library_of(data)
    new_lib = dict(data.get("library") or {})
    for old in [m for m in new_lib if m.startswith("CF") and m[2:].isdigit()]:
        new_lib.pop(old)
    kinds, out = {}, []
    for a, b2 in found:
        cs = []
        for p_ in (a, b2):
            st = lib.get(B.node_mark(data, lib, p_[0], p_[1], "PC")) or {}
            cs.append(max(float(st.get("b", 0.2) or 0.2), float(st.get("h", 0.2) or 0.2)))
        # the room across the line: half way to a footing beside it (its own share), less the gap
        ax = abs(a[1] - b2[1]) < 1e-6                     # the pair along x
        lo, hi = (min(a[0], b2[0]), max(a[0], b2[0])) if ax else (min(a[1], b2[1]), max(a[1], b2[1]))
        b_max = None
        for k_, (sw, _sl) in sq.items():
            if k_ in (a, b2):
                continue
            along, perp = (k_[0], abs(k_[1] - a[1])) if ax else (k_[1], abs(k_[0] - a[0]))
            if perp < 1e-6 or not (lo - sw < along < hi + sw):
                continue
            room = min(perp - CF.GAP, 2 * (perp - sw / 2 - CF.GAP))
            b_max = room if b_max is None else min(b_max, room)
        r = CF.design(a, b2, loads.get(a, 0.0), loads.get(b2, 0.0), D_, cs[0], cs[1], b_["soil"],
                      b_["concrete"], float(b_.get("fc", 240) or 240), float(b_.get("fy_db", 4000) or 4000),
                      sq[a], sq[b2], max([t_ for k_, (_s, t_) in need.items()
                                            if (round(k_[0], 3), round(k_[1], 3)) in (a, b2)] + [0.30]),
                      b_max=b_max, depth=float(base.get("depth") or 1.5))
        if max(r["w"], r["l"]) > C._SIZE_RANGE["footing"]["l"][1] + 1e-9:
            # longer than a footing can be (16 Dec: a 3.70 × 10.25 m CF under columns 4 m apart was reset to
            # 1.00 m by the input check and failed) — no combined footing: the singles stay and the clash
            # rule below puts the house on piles (auto) or warns (spread chosen)
            notes.append(f"ฐานรากร่วมเสา ({a[0]:.2f}, {a[1]:.2f}) + ({b2[0]:.2f}, {b2[1]:.2f}) ต้องยาว "
                         f"{max(r['w'], r['l']):.2f} ม. เกินจริง — ไม่ใช้ฐานรากร่วม ควรใช้ฐานรากบนเสาเข็ม")
            continue
        key = (r["w"], r["l"], r["t"], r["bars"], r["bars_y"], r["top"]) if r["along_x"] else \
            (r["l"], r["w"], r["t"], r["bars_y"], r["bars"], r["top"])
        mark = kinds.setdefault(key, f"CF{len(kinds) + 1}")
        new_lib[mark] = dict(base, kind="footing", w=r["w"], l=r["l"], t=r["t"], bars=r["bars"],
                             bars_y=r["bars_y"], top=r["top"], combined=True, piles=0)
        data.setdefault("combined_footings", []).append(
            {"mark": mark, "nodes": [list(a), list(b2)], "cx": r["cx"], "cy": r["cy"]})
        for p_ in (a, b2):
            m_ = marks[side_of[next(k for k in side_of if (round(k[0], 3), round(k[1], 3)) == p_)]]
            counts[m_] = counts.get(m_, 0) - 1
        out.append(f"{mark} (ขั้น 2 ฐานรากร่วม): เสา ({a[0]:.2f}, {a[1]:.2f}) + ({b2[0]:.2f}, {b2[1]:.2f}) · "
                   f"{r['w']:.2f} × {r['l']:.2f} × {r['t']:.2f} ม. · " + " · ".join(r["notes"]))
    # three columns or more whose footings touch (owner, 24 Dec): one footing on the soil under them all
    def _cs(g):
        out_ = []
        for p_ in g:
            st = lib.get(B.node_mark(data, lib, p_[0], p_[1], "PC")) or {}
            out_.append(max(float(st.get("b", 0.2) or 0.2), float(st.get("h", 0.2) or 0.2)))
        return out_
    runs = []
    for g0 in CF.multi(sq):                            # a long row: footings of a few columns each
        parts = CF.split(g0, _cs(g0))
        ax0 = 0 if max(p_[0] for p_ in g0) - min(p_[0] for p_ in g0) >= max(p_[1] for p_ in g0) - min(p_[1] for p_ in g0) else 1
        runs += [(g, None if len(parts) == 1 else ax0) for g in parts]
    for g, hold in runs:
        cs = _cs(g)
        r = CF.design_group(g, [loads.get(k, 0.0) for k in g], D_, cs, b_["soil"], conc=b_["concrete"],
                            fc=float(b_.get("fc", 240) or 240), fy=float(b_.get("fy_db", 4000) or 4000),
                            depth=float(base.get("depth") or 1.5),
                            edges={i: sq[k][0] / 2 for i, k in enumerate(g)},
                            t0=max([t_ for k_, (_s, t_) in need.items()
                                    if (round(k_[0], 3), round(k_[1], 3)) in g] + [0.30]), hold=hold)
        if max(r["w"], r["l"]) > C._SIZE_RANGE["footing"]["l"][1] + 1e-9:
            notes.append(f"ฐานรากร่วม {len(g)} เสา ต้องยาว {max(r['w'], r['l']):.2f} ม. เกินจริง — "
                         "ไม่ใช้ฐานรากร่วม ควรใช้ฐานรากบนเสาเข็ม")
            continue
        key = (r["w"], r["l"], r["t"], r["bars"], r["bars_y"], r["top"], len(g))
        mark = kinds.setdefault(key, f"CF{len(kinds) + 1}")
        new_lib[mark] = dict(base, kind="footing", w=r["w"], l=r["l"], t=r["t"], bars=r["bars"],
                             bars_y=r["bars_y"], top=r["top"], combined=True, piles=0, group=len(g))
        data.setdefault("combined_footings", []).append(
            {"mark": mark, "nodes": [list(k) for k in g], "cx": r["cx"], "cy": r["cy"]})
        for p_ in g:
            m_ = marks[side_of[next(k for k in side_of if (round(k[0], 3), round(k[1], 3)) == p_)]]
            counts[m_] = counts.get(m_, 0) - 1
        out.append(f"{mark} (ขั้น 2 ฐานรากร่วมหลายเสา): " + " + ".join(f"({k[0]:.2f}, {k[1]:.2f})" for k in g)
                   + f" · {r['w']:.2f} × {r['l']:.2f} × {r['t']:.2f} ม. · " + " · ".join(r["notes"]))
    data["library"] = new_lib
    return out + notes


# -- columns and stumps: one section, the steel by load ------------------------------------------

def _ratio(m, spec, b_) -> float:
    """The column's ratio for a candidate ``spec``: SDM the P-M curve (and the two-axis load contour
    when the beams of both directions bend it), WSD the members' own ACI 318-63 check (9 Dec)."""
    w_ = getattr(m, "wsd", None)
    if w_:
        return C.wsd_column_check(spec, b_, float(b_["fc"]), w_["P"], w_["M"], w_["Lu"], w_.get("Mxy"),
                                  bool(w_.get("dbl")))["r"]
    dia = m.diagram
    if dia is None:
        return m.ratio
    mu, dl = dia.Mu, 1.0
    if hasattr(dia, "M0"):
        _sl, dl = C.column_magnifier(spec, b_, dia.Pu, dia.Lu)
        if dl >= 9.9:
            return 9.9
        mu = dia.M0 * dl
    r = C.pm_ratio(C.pm_curve(spec, b_), mu, dia.Pu)
    mxy = getattr(dia, "Mxy", None)
    if mxy and min(mxy) > 1.0:
        r = max(r, C.biaxial_ratio(spec, b_, dia.Pu, mxy[0] * dl, mxy[1] * dl))
    return r


def design_columns(data, res, target: float = 0.98) -> list:
    """The ground-floor columns and the stumps share one section (and the
    ground beams its width); every column point gets the least bars that
    pass, the points grouped into C1.. / PC1.. by those bars."""
    from core import wanic_building as B
    lib = B.library_of(data)
    b_ = res["basis"]
    E = B.elements(data)
    col0 = {(round(c["x"], 3), round(c["y"], 3)): c for c in E["columns"] if c.get("floor", 0) == 0}
    by_point = {}                                          # (x, y, role) → [members]
    for m in res["members"]:
        if m.group != "column" or (m.diagram is None and not getattr(m, "wsd", None)):
            continue
        try:
            xy = m.name.split("(")[1].split(")")[0]
            x, y = (round(float(v), 3) for v in xy.split(","))
        except (IndexError, ValueError):
            continue
        if " ชั้น " in m.name and m.name.startswith(UPPER):   # an upper storey's own section (upper_columns)
            continue
        # an upper storey that shares the ground floor's section (its own moment governs, 20 Dec): the
        # one section of that point is chosen to pass it too
        role = "PC" if "ตอม่อ" in m.name else "C"
        by_point.setdefault((x, y, role), []).append(m)
    # an upper storey's column on the ground point's section is listed only while it does not pass: the
    # one seen in an earlier round stays in, so the next round does not take the lighter bars back (20 Dec)
    seen = data.setdefault("_col_seen", {})
    for key, ms in by_point.items():
        for m in ms:
            seen[(key, m.name.split(" ที่ ")[0].split(" ", 1)[-1] if " ชั้น " in m.name else "")] = m
    for (key, tag), m in seen.items():
        if tag and key in by_point and not any(" ชั้น " in q.name and q.name.split(" ที่ ")[0].split(" ", 1)[-1] == tag
                                               for q in by_point[key]):
            by_point[key].append(m)
    if not by_point:
        return []
    cmark = next((c["mark"] for c in col0.values()), "C1")
    base_c = dict(lib.get(cmark) or lib.get("C1") or {})
    base_p = dict(lib.get("PC1") or {})
    b = max(float(base_c.get("b", 0.2)), float(base_p.get("b", 0.2)))
    # the owner (9 Dec): a beam is never wider than the column it frames into — when «แก้ไขให้ผ่าน» had to
    # widen a beam, the columns (and stumps) grow to it and get the bars of the bigger section (ρ ≥ 1 %)
    wide = max((float(v.get("b", 0) or 0) for v in lib.values() if v.get("kind") == "beam"), default=0.0)
    if wide > b + 1e-6:
        b = round(math.ceil(wide / 0.05 - 1e-9) * 0.05, 2)
    b_start, econ = b, True
    for _grow in range(10):
        bars, ok = {}, True
        for (x, y, role), ms in by_point.items():
            spec0 = dict(base_p if role == "PC" else base_c, b=b, h=b)
            pick = None
            for n, d in BARS:
                As_ = n * math.pi * (d / 10) ** 2 / 4
                if As_ > RHO_MAX * b * b * 1e4 or As_ < 0.01 * b * b * 1e4:     # 1 % ≤ ρ ≤ 4 % (ACI 10.9)
                    continue
                if econ and not _econ(b, n, d):           # the economical range first (review 29 Dec)
                    continue
                gap, gmin = R.col_clear(b, b, R.parse_bar(f"{n}-DB{d}"), 6,
                                        R.cover_of({"main": f"{n}-DB{d}"}, "stump" if role == "PC" else "column"))
                if gap < gmin - 5e-4:
                    continue                               # clear gap ≥ 1.5 db and 4 cm (ACI 25.2.3 / วสท.)
                if As_ < float((data.get("_lat_as") or {}).get(role, 0.0)) - 1e-6:
                    continue                               # the bars the wind / earthquake needs (lateral_fix)
                sp = dict(spec0, main=f"{n}-DB{d}")
                if all(_ratio(m, sp, b_) <= target for m in ms):  # 2 % margin: never on the edge
                    pick = (n * (d ** 2), n, d)
                    break
            if pick is None:
                ok = False
                break
            bars[(x, y, role)] = pick
        if ok:
            break
        if econ and b >= b_start + 3 * SECTION_STEP - 1e-9:   # 15 cm larger and still not: the full 4 % at the start
            econ, b = False, b_start
            continue
        b = round(b + SECTION_STEP, 2)
    else:
        return [f"เสา/ตอม่อ: แก้อัตโนมัติไม่ได้ (หน้าตัดเกิน {b * 100:.0f} ซม.) — ให้วิศวกรออกแบบเฉพาะ"]
    new_lib = dict(data.get("library") or {})
    lines = []
    for role, base, prefix in (("C", base_c, "C"), ("PC", base_p, "PC")):
        picks = sorted({v for k, v in bars.items() if k[2] == role})
        for old in [mk for mk, v in lib.items() if v.get("kind") == ("column" if role == "C" else "stump")
                    and mk not in (f"{prefix}1",) and not mk.startswith(UPPER)]:
            new_lib.pop(old, None)
        names = {}
        for i, (_a, n, d) in enumerate(picks, 1):
            mk = f"{prefix}{i}"
            new_lib[mk] = {**base, **(new_lib.get(mk) or {}),
                           "kind": "column" if role == "C" else "stump", "b": b, "h": b, "main": f"{n}-DB{d}"}
            names[(n, d)] = mk
        cnt = {}
        for (x, y, r_), (_a, n, d) in bars.items():
            if r_ != role:
                continue
            _assign(data, x, y, role, names[(n, d)])
            cnt[names[(n, d)]] = cnt.get(names[(n, d)], 0) + 1
        for (n, d), mk in sorted(names.items(), key=lambda t: t[1]):
            lines.append(f"{mk} ({'ขั้น 3 ตอม่อ' if role == 'PC' else 'ขั้น 6 เสา'}): {b * 100:.0f}×{b * 100:.0f} ซม. "
                         f"เหล็กยืน {n}-DB{d} · {cnt.get(mk, 0)} ต้น")
    gb = [mk for mk, v in lib.items() if v.get("kind") == "beam" and mk.startswith("GB")]
    for mk in gb:                                          # the ground beams as wide as the columns
        if abs(float(lib[mk].get("b", 0.2)) - b) > 1e-6:
            new_lib[mk] = dict(new_lib.get(mk) or lib[mk], b=b)
            extra = ""
            st_ = _min_stirrup(data, new_lib[mk].get("stir"), b)   # wider: Av,min = 3.5bws/fy grows (30 Dec)
            if st_ and st_ != new_lib[mk].get("stir"):
                extra = f" · ปลอก {new_lib[mk].get('stir')} → {st_} (ปลอกขั้นต่ำ 3.5bws/fy)"
                new_lib[mk]["stir"] = st_
            lines.append(f"{mk} (ขั้น 4 คานคอดิน): กว้าง {b * 100:.0f} ซม. เท่าเสา/ตอม่อ{extra}")
    data["library"] = new_lib
    return lines


def _min_stirrup(data, stir, b):
    """The stirrup a beam ``b`` m wide needs at least (Av ≥ 3.5·bw·s/fy, two legs): the given one kept when it
    is enough, else the same bar closer, then RB9 (owner 30 Dec: GB1 widened to the column's 35 cm with RB6@0.15
    failed at 135 % on the least stirrups alone)."""
    from core import wanic_calc as C_
    from core import wanic_rc as R_
    fy = float(C_.basis(data or {}).get("fy_rb", 2400.0) or 2400.0)
    cur = R_.parse_bar(stir) if stir else None
    s0 = float(cur.s) if cur and cur.s else 0.15
    d0 = int(cur.d) if cur and cur.d else 6
    kind = cur.kind if cur and cur.kind else "RB"

    def ok(d, sp):
        return 2 * math.pi * (d / 10) ** 2 / 4 * fy >= 3.5 * b * 100 * sp * 100 - 1e-6        # two legs, cm²
    if ok(d0, s0):
        return stir
    for d, sp in ((d0, 0.125), (d0, 0.10), (9, s0), (9, 0.125), (9, 0.10), (12, 0.10)):
        if d >= d0 and sp <= s0 + 1e-9 and ok(d, sp):
            return f"{kind}{d}@{sp:g}"
    return stir


# -- the upper storeys' columns: one smaller section (owner 14 Dec, as the engineer's set A01 S-09) --------

UPPER = "CU"                                 # the upper storeys' column marks (never renamed by design_columns)
MIN_COL = 0.20


def _clear_upper(data):
    for rec in (data.get("assign") or {}).values():
        if isinstance(rec, dict):
            for k in [k for k in rec if k.startswith("C:")]:
                rec.pop(k)
    lib = data.get("library") or {}
    for mk in [mk for mk in lib if mk.startswith(UPPER)]:
        lib.pop(mk)


def upper_columns(data, target: float = 0.98) -> list:
    """From the second storey up the column keeps the ground floor's section (owner 21 Dec «ถ้าหน้าตัดเสา
    มีขนาดไม่เท่ากัน ให้มีขนาดเสาเท่ากัน เพื่อความสวยงาม และรับกำลังได้ดี»): no step in the face, no gap
    beside the wall — only the vertical bars may be fewer, «CU1», where the lightest set that passes
    (1 % ≤ ρ ≤ 4 %, the clear gap, the drift and the province's wind/earthquake unchanged) is lighter
    than the ground floor's. A building of one storey, or one whose ground columns differ, keeps one mark
    up the whole height. The Thai line of what changed."""
    from core import wanic_building as B
    _clear_upper(data)
    E = B.elements(data)
    n = int(E["n"])
    if n < 2:
        return []
    lib = B.library_of(data)
    col0 = [c for c in E["columns"] if int(c.get("floor", 0)) == 0]
    if not col0:
        return []
    secs = {(round(float(lib[c["mark"]].get("b", 0.2)), 3), round(float(lib[c["mark"]].get("h", 0.2)), 3),
             lib[c["mark"]].get("main")) for c in col0}
    if len(secs) != 1:
        return []
    b, h, main0 = next(iter(secs))
    bar0 = R.parse_bar(main0)
    if not bar0 or not bar0.n:
        return []
    as0 = bar0.n * bar0.area
    base = dict(lib[col0[0]["mark"]])
    drift0 = bool(drift_bad(data))
    lat0 = bool(lateral_bad(data)[0])
    pts = sorted({(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"] if int(c.get("floor", 0)) >= 1})
    upper_floors = range(1, n)
    mk = f"{UPPER}1"
    cands = []
    for nb, d in BARS:
        if nb % 2 or (abs(b - h) < 1e-6 and nb % 4):
            continue
        As_ = nb * math.pi * (d / 10) ** 2 / 4
        if As_ > RHO_MAX * b * h * 1e4 or As_ < 0.01 * b * h * 1e4 or As_ >= as0 - 1e-6:
            continue
        gap, gmin = R.col_clear(b, h, R.parse_bar(f"{nb}-DB{d}"), 6, R.cover_of({"main": f"{nb}-DB{d}"}, "column"))
        if gap >= gmin - 5e-4:
            cands.append((As_, nb, d))
    for _As, nb, d in sorted(cands):
        data.setdefault("library", {})[mk] = {**base, "kind": "column", "b": b, "h": h, "main": f"{nb}-DB{d}"}
        a = data.setdefault("assign", {})
        for x, y in pts:
            rec = dict(a.get(_node(x, y)) or {})
            for f in upper_floors:
                rec[f"C:{f}"] = mk
            a[_node(x, y)] = rec
        res = C.analyse(data)
        b_ = res["basis"]
        ms = [m for m in res["members"] if m.group == "column" and m.name.startswith(mk + " ")]
        if not ms or any(_ratio(m, data["library"][mk], b_) > target for m in ms) or \
                any(not m.ok for m in ms) or (drift_bad(data) and not drift0) or (not lat0 and lateral_bad(data)[0]):
            _clear_upper(data)
            continue
        return [f"{mk} (ขั้น 6 เสาชั้นบน): ชั้น {'2' if n == 2 else f'2–{n}'} หน้าตัด {b * 100:.0f}×{h * 100:.0f} ซม. "
                f"เท่าเสาชั้น 1 เหล็กยืน {nb}-DB{d} (เสาชั้น 1 {main0}) · {len(pts) * (n - 1)} ต้น"]
    return []


# -- the whole loop ---------------------------------------------------------------------------

def drift_bad(data) -> list:
    """The storeys whose drift fails: [(direction, storey, D, limit)] — [] when the lateral check is off
    (the drift is computed for the new seismic standard only) or every storey passes."""
    try:
        from core import wanic_lateral as L
        lat = L.analyse(data)
    except Exception:                                    # noqa: BLE001 - no lateral check: nothing to fix
        return []
    out = []
    for d_, rows in (lat.get("drift") or {}).items():
        for r in rows or []:
            if not r.get("ok", True):
                out.append((d_, r["storey"], r["D"], r["limit"]))
    return out


def drift_fix(data, step: float = 0.05, top: float = 0.60, beam_top: float = 0.80) -> list:
    """The frame made stiffer 5 cm at a time — every column section (and the stumps under them) up to
    ``top``, every beam deeper up to ``beam_top`` — until no storey drifts past the limit; the Thai lines
    of what changed."""
    from core import wanic_building as B
    bad = drift_bad(data)
    if not bad:
        return []
    lib = B.library_of(data)
    cols = [mk for mk, sp in lib.items() if sp.get("kind") in ("column", "stump")]
    beams = [mk for mk, sp in lib.items() if sp.get("kind") == "beam"]
    start = {mk: (float(lib[mk]["b"]), float(lib[mk]["h"])) for mk in cols + beams}
    for _i in range(12):
        own = data.setdefault("library", {})
        now = B.library_of(data)
        grew = False
        for mk in cols:
            b, h = float(now[mk]["b"]), float(now[mk]["h"])
            if max(b, h) + step <= top + 1e-9:
                own.setdefault(mk, {}).update(b=round(b + step, 3), h=round(h + step, 3))
                grew = True
        for mk in beams:
            h = float(now[mk]["h"])
            if h + step <= beam_top + 1e-9:
                own.setdefault(mk, {}).update(h=round(h + step, 3))
                grew = True
        if not grew:
            break
        bad = drift_bad(data)
        if not bad:
            break
    after = B.library_of(data)
    lines = []
    for mk in cols + beams:
        b0, h0 = start[mk]
        b1, h1 = float(after[mk]["b"]), float(after[mk]["h"])
        if (b1, h1) != (b0, h0):
            lines.append(f"{mk} ขยายหน้าตัด {b0 * 100:g}×{h0 * 100:g} → {b1 * 100:g}×{h1 * 100:g} ซม. "
                         + ("ให้การเคลื่อนตัวระหว่างชั้น (drift) ผ่าน" if not bad else
                            "แล้ว drift ยังเกินเกณฑ์ — ต้องเพิ่มผนังรับแรงเฉือน/โครงค้ำยัน หรือเพิ่มแนวเสา"))
    return lines


def lateral_bad(data) -> tuple:
    """(columns, footings) whose wind / earthquake check fails (wanic_lateral, the province's own wind zone
    and seismic area) — ([], []) when the lateral check does not run."""
    try:
        from core import wanic_lateral as L
        if not L.wanted(data):
            return [], []
        lat = L.analyse(data)
    except Exception:                                    # noqa: BLE001 - no lateral check: nothing to fix
        return [], []
    return ([c for c in lat.get("checks") or [] if c.get("ratio", 0.0) > 1.0],
            [f for f in lat.get("footings") or [] if f.get("ratio", 0.0) > 1.0])


def ground_beams_bad(data) -> list:
    """The ground beams whose end moment under the sway fails (wanic_lateral.ground_beam_checks)."""
    try:
        from core import wanic_lateral as L
        if not L.wanted(data):
            return []
        return [g for g in L.analyse(data).get("ground_beams") or [] if g.get("ratio", 0.0) > 1.0]
    except Exception:                                    # noqa: BLE001 - no lateral check: nothing to fix
        return []


GB_BARS = [(n, d) for d in (12, 16, 20) for n in (2, 3, 4, 5)]


#: the widest ground beam the auto-design lays (m) before it hands the beam to the engineer
GB_B_MAX = 0.40


def ground_beam_fix(data, step: float = 0.05, top: float = 0.80) -> list:
    """Owner 16 Dec: a ground beam that cannot hold the column feet under the province's earthquake/wind
    gets more top and bottom bars first (as the DPT earthquake house, 3-DB16 over the supports), 5 cm
    deeper only when one layer is full; the Thai lines of what changed."""
    from core import wanic_building as B
    bad = ground_beams_bad(data)
    if not bad:
        return []
    lib0 = copy.deepcopy(B.library_of(data))
    for _i in range(30):
        own = data.setdefault("library", {})
        now = B.library_of(data)
        grew = False
        for g in bad:
            mk = g["mark"]
            sp = now.get(mk) or {}
            b = float(sp.get("b", 0.2) or 0.2)
            upd = {}
            for key in ("top", "bot"):
                cur = R.parse_bar(sp.get(key))
                cur_as = cur.n * cur.area if cur and cur.n else 0.0
                for n, d in sorted(GB_BARS, key=lambda t: t[0] * t[1] ** 2):
                    bar = R.parse_bar(f"{n}-DB{d}")
                    gap = (b - 2 * 0.04 - 2 * 0.009 - n * d / 1000) / max(n - 1, 1)
                    if n * bar.area > cur_as + 1e-6 and gap >= max(0.025, d / 1000) - 1e-9:
                        upd[key] = f"{n}-DB{d}"
                        break
            if upd:
                own.setdefault(mk, {}).update(**upd)
                grew = True
            elif float(sp.get("h", 0.4)) + step <= top + 1e-9:
                own.setdefault(mk, {}).update(h=round(float(sp.get("h", 0.4)) + step, 3))
                grew = True
            elif b + step <= GB_B_MAX + 1e-9:
                # owner 26 Dec (the district's Ss): bars and depth full — 5 cm wider, room for one more bar
                own.setdefault(mk, {}).update(b=round(b + step, 3))
                grew = True
        if not grew:
            break
        bad = ground_beams_bad(data)
        if not bad:
            break
    after = B.library_of(data)
    lines = []
    for mk, sp in after.items():
        s0 = lib0.get(mk) or {}
        if sp.get("kind") == "beam" and any(sp.get(k) != s0.get(k) for k in ("top", "bot", "h", "b")):
            lines.append(f"{mk} (คานคอดินรับโมเมนต์โคนเสาจากแรงแผ่นดินไหว/ลม): {float(sp['b']) * 100:g}×"
                         f"{float(sp['h']) * 100:g} ซม. บน {sp.get('top')} ล่าง {sp.get('bot')}")
    if bad:
        lines.append("คานคอดินยังรับโมเมนต์โคนเสาจากแรงด้านข้างไม่ได้หลังเพิ่มเหล็ก/ความลึกเต็มที่ — วิศวกรออกแบบเอง")
    return lines


#: closed stirrups for a beam's torsion (พื้นยื่นที่ไม่มีพื้นด้านในถ่วง), lightest first at each spacing
TOR_STIRRUPS = ("RB6", "RB9", "DB10", "DB12")
TOR_SPACING = (0.20, 0.15, 0.125, 0.10, 0.075)


def torsion_fix(data, step: float = 0.05, top: float = 0.80) -> list:
    """17 Dec: the beam a cantilever slab hangs from with no slab behind it, its torsion over what its stirrups
    take (wanic_calc.beam_torsion): the lightest closed stirrup that holds At/s + Av/2s per leg, 5 cm deeper when
    the section itself is too small (or no stirrup is enough); the Thai lines of what changed."""
    from core import wanic_building as B
    lib0 = copy.deepcopy(B.library_of(data))
    left = []
    for _i in range(12):
        bad = [m for m in failing(C.analyse(data)) if getattr(m, "tor", None)]
        if not bad:
            left = []
            break
        left = bad
        own = data.setdefault("library", {})
        now = B.library_of(data)
        grew = False
        for m in bad:
            mk, need, sect = m.tor["mark"], m.tor["need"], m.tor["section"]
            sp = now.get(mk) or {}
            pick = None
            if sect <= 1.0:
                opts = [(R.parse_bar(f"{d}@{s_:.3f}"), f"{d}@{s_:g}") for s_ in TOR_SPACING for d in TOR_STIRRUPS]
                opts = [(b_.area / b_.s, lab) for b_, lab in opts if b_ and b_.s]
                ok = sorted((a_, lab) for a_, lab in opts if a_ / 100 >= need - 1e-9)
                pick = ok[0][1] if ok else None
            if not m.tor.get("web_ok", True):            # the side bars of the torsion (Al, ACI 11.6.3.7)
                h_ = float(sp.get("h", 0.4))
                webs = [f"{n_}-DB{d_}" for d_ in (12, 16, 20) for n_ in (2, 4, 6)
                        if n_ // 2 >= max(1, math.ceil(h_ / 0.30) - 1)]
                webs = sorted(webs, key=lambda t: R.parse_bar(t).n * R.parse_bar(t).area)
                w_ = next((t for t in webs if R.parse_bar(t).n * R.parse_bar(t).area >= m.tor["Al"] - 1e-9), webs[-1])
                if w_ != sp.get("web"):
                    own.setdefault(mk, {}).update(web=w_)
                    grew = True
                    continue
            if pick and pick != sp.get("stir"):
                own.setdefault(mk, {}).update(stir=pick)
                grew = True
            elif float(sp.get("h", 0.4)) + step <= top + 1e-9:
                own.setdefault(mk, {}).update(h=round(float(sp.get("h", 0.4)) + step, 3))
                grew = True
        if not grew:
            break
    after = B.library_of(data)
    lines = []
    for mk, sp in after.items():
        s0 = lib0.get(mk) or {}
        if sp.get("kind") == "beam" and any(sp.get(k) != s0.get(k) for k in ("stir", "h", "web")):
            lines.append(f"{mk} (รับแรงบิดจากพื้นยื่น ACI 318-99 ข้อ 11.6): {float(sp['b']) * 100:g}×"
                         f"{float(sp['h']) * 100:g} ซม. ปลอกปิด {sp.get('stir')}"
                         + (f" · เหล็กข้าง {sp['web']}" if sp.get("web") else ""))
    if left:
        lines.append("คานรับพื้นยื่นยังรับแรงบิดไม่ได้หลังเพิ่มปลอก/ความลึกเต็มที่ — วิศวกรออกแบบเอง")
    return lines


def _bar_options(b: float, role: str, econ: bool = False) -> list:
    """[(As cm², n, d)] of a square column ``b`` m: 1 % ≤ ρ ≤ 4 % (``econ``: the economical range) and the
    clear gap, lightest first."""
    out = []
    for n, d in BARS:
        As_ = n * math.pi * (d / 10) ** 2 / 4
        if As_ > RHO_MAX * b * b * 1e4 or As_ < 0.01 * b * b * 1e4:
            continue
        if econ and not _econ(b, n, d):
            continue
        gap, gmin = R.col_clear(b, b, R.parse_bar(f"{n}-DB{d}"), 6,
                                R.cover_of({"main": f"{n}-DB{d}"}, "stump" if role == "PC" else "column"))
        if gap >= gmin - 5e-4:
            out.append((As_, n, d))
    return sorted(out)


def lateral_fix(data, step: float = 0.05, top: float = 0.60, foot_top: float = 4.0) -> list:
    """Owner 16 Dec «นำรายการคำนวณโครงสร้างของแต่ละจังหวัดมาใช้ … เพื่อความปลอดภัย»: the columns (and the
    stumps) made 5 cm larger while a column fails under the province's wind or earthquake (P-M with the
    sway moment), the spread footings 10 cm wider while one fails (soil both edges, sliding, overturning);
    the Thai lines of what changed."""
    from core import wanic_building as B
    cols_bad, foots_bad = lateral_bad(data)
    if not cols_bad and not foots_bad:
        return []
    lib = B.library_of(data)
    cols = [mk for mk, sp in lib.items() if sp.get("kind") in ("column", "stump")]
    start = {mk: (float(sp.get("b", 0) or 0), float(sp.get("h", sp.get("l", 0)) or 0), float(sp.get("w", 0) or 0),
                  float(sp.get("l", 0) or 0)) for mk, sp in lib.items()}
    main0 = {mk: sp.get("main") for mk, sp in lib.items()}
    floor_as = data.setdefault("_lat_as", {})          # the bars the sway needs: design_columns keeps them
    for _i in range(40):
        own = data.setdefault("library", {})
        now = B.library_of(data)
        grew = False
        if cols_bad:
            # owner 16 Dec (DPT earthquake house: 20×20 cm columns 4-DB16): more bars first, the section
            # 5 cm larger only when the bars at this size are used up (ρ ≤ 4 %, the clear gap)
            bad_marks = {c["col"].split(" ", 1)[0] for c in cols_bad}
            grow_marks = [mk for mk in cols if mk in bad_marks or (now[mk].get("kind") == "stump"
                          and any(not m.startswith(UPPER) for m in bad_marks))]
            for mk in grow_marks:
                sp = now[mk]
                b, h = float(sp["b"]), float(sp["h"])
                role = "PC" if sp.get("kind") == "stump" else "C"
                cur = R.parse_bar(sp.get("main"))
                cur_as = cur.n * cur.area if cur and cur.n else 0.0
                # the economical bars first; the full 4 % only once the section is at its largest
                at_top = max(b, h) + step > top + 1e-9
                nxt = next((o for o in _bar_options(b, role, econ=not at_top) if o[0] > cur_as + 1e-6), None)
                if nxt is not None:
                    own.setdefault(mk, {}).update(main=f"{nxt[1]}-DB{nxt[2]}")
                    grew = True
                elif max(b, h) + step <= top + 1e-9:
                    b1 = round(max(b, h) + step, 3)
                    first = _bar_options(b1, role, econ=True) or _bar_options(b1, role)
                    upd = dict(b=b1, h=b1)
                    if first:
                        upd["main"] = f"{first[0][1]}-DB{first[0][2]}"
                    own.setdefault(mk, {}).update(**upd)
                    grew = True
            now = B.library_of(data)
            for role in ("C", "PC"):
                got = [R.parse_bar(now[mk].get("main")) for mk in grow_marks if not mk.startswith(UPPER)
                       and ("PC" if now[mk].get("kind") == "stump" else "C") == role]
                got = [g.n * g.area for g in got if g and g.n]
                if got:
                    floor_as[role] = max(got)
        for mk in {f["mark"] for f in foots_bad}:
            sp = now.get(mk) or {}
            if sp.get("kind") != "footing" or int(sp.get("piles") or 0):
                continue
            w, l_ = float(sp.get("w", 1.0)), float(sp.get("l", 1.0))
            if max(w, l_) + 0.10 <= foot_top + 1e-9:
                own.setdefault(mk, {}).update(w=round(w + 0.10, 2), l=round(l_ + 0.10, 2))
                grew = True
                lf = data.setdefault("_lat_foot", {})      # design_footings keeps the size at these points
                for f_ in foots_bad:
                    if f_["mark"] == mk:
                        k_ = f"{round(f_['x'], 3)},{round(f_['y'], 3)}"
                        lf[k_] = max(lf.get(k_, 0.0), round(max(w, l_) + 0.10, 2))
        if not grew:
            break
        cols_bad, foots_bad = lateral_bad(data)
        if not cols_bad and not foots_bad:
            break
    after = B.library_of(data)
    lines = []
    for mk, (b0, h0, w0, l0) in start.items():
        sp = after.get(mk) or {}
        if sp.get("kind") in ("column", "stump") and (float(sp["b"]), float(sp["h"])) != (b0, h0):
            lines.append(f"{mk} ขยายหน้าตัด {b0 * 100:g}×{h0 * 100:g} → {float(sp['b']) * 100:g}×"
                         f"{float(sp['h']) * 100:g} ซม. เหล็กยืน {sp.get('main')} (เพิ่มเหล็กเต็มที่แล้วจึงขยาย) "
                         "ให้รับแรงลม/แผ่นดินไหวของจังหวัดที่ก่อสร้างได้")
        elif sp.get("kind") in ("column", "stump") and sp.get("main") != main0.get(mk):
            lines.append(f"{mk} เพิ่มเหล็กยืน {main0.get(mk)} → {sp.get('main')} (หน้าตัด {b0 * 100:g}×{h0 * 100:g} ซม. "
                         "เท่าเดิม) ให้รับแรงลม/แผ่นดินไหวของจังหวัดที่ก่อสร้างได้")
        elif sp.get("kind") == "footing" and (float(sp.get("w", 0)), float(sp.get("l", 0))) != (w0, l0):
            lines.append(f"{mk} ขยายฐาน {w0:.2f}×{l0:.2f} → {float(sp['w']):.2f}×{float(sp['l']):.2f} ม. "
                         "ให้รับแรงลม/แผ่นดินไหวของจังหวัดที่ก่อสร้างได้ (แรงดันดิน การเลื่อน การพลิกคว่ำ)")
    if cols_bad or foots_bad:
        lines.append("แรงลม/แผ่นดินไหวของจังหวัดยังเกินกำลังหลังขยายเต็มที่ — ต้องเพิ่มแนวเสา ผนังรับแรงเฉือน "
                     "หรือโครงค้ำยัน (วิศวกรออกแบบเอง)")
    return lines


def failing(res) -> list:
    return sorted((m for m in res["members"] if not m.ok), key=lambda m: -m.ratio)


def roof_fixes(data, res) -> list:
    """The failing roof members (owner, 1 Dec «ใช้อกไก่คู่หรืออกไก่เดียว … ช่วยแก้ไข»): the lightest
    section of the same family, single or two back to back where the member can be laid double —
    written to the settings. One line per change."""
    from core import wanic_advice as AD
    out = []
    s = dict(data.get("settings") or {})
    done = set()
    for m in res["members"]:
        if not m.ok and m.name.startswith("วัสดุมุง"):
            out += _cover_fix(data)
            s.update({k_: data["settings"][k_] for k_ in ("tile", "rafter_sp", "purlin_sp")
                      if k_ in data["settings"]})
            continue
        if m.ok or m.group != "roof" or " — " in m.name:
            continue
        fx = AD.member_fix(res, data, m)
        if not fx or fx.get("target") != "setting" or not fx.get("changes") or fx["key"] in done:
            continue
        done.add(fx["key"])
        old = s.get(fx["key"])
        s.update(fx["changes"])
        dbl = fx["changes"].get(f"dbl_{fx['key']}")
        out.append(f"{m.name.split(' ')[0]}: {old} → {fx['changes'][fx['key']]}"
                   + (" วางคู่" if dbl else (" วางเดี่ยว" if dbl is False else "")))
    if out:
        data["settings"] = s
    return out


def _cover_fix(data) -> list:
    """The covering's own rules (review 27 Dec): the rafter and batten spacing brought within the maker's, and a
    roof too flat for its tiles covered with metal sheet instead. Writes the settings; one line per change."""
    from core import wanic_building as B
    from core import wanic_catalog as CAT
    out = []
    s = data.setdefault("settings", {})
    eff = B.settings_of(data)                       # the pitch and spacings as the roof is built (a lean-to's own)
    name = (CAT.ROOF_TILES.get(eff.get("tile", ""), {}) or {}).get("name", "")
    pitch = float(eff.get("pitch") or 0.0)
    for key, pmin, rmax, pmax, _t in C.COVER_RULES:
        if key not in name:
            continue
        if pitch < C.COVER_MIN_PITCH.get(key, pmin) - 1e-6:
            new = CAT.ROOF_TILES[C.FLAT_COVER]["name"]
            out.append(f"วัสดุมุง: {name} → {new} (มุมเอียง {pitch:g}° ต่ำเกินกว่าจะมุงกระเบื้อง)")
            s["tile"] = C.FLAT_COVER
            return out + _cover_fix(data)
        if rmax and float(eff.get("rafter_sp") or 0) > rmax + 1e-6:
            out.append(f"ระยะจันทัน: @{float(eff['rafter_sp']):.2f} → @{rmax:.2f} ม. (ตามวัสดุมุง)")
            s["rafter_sp"] = rmax
        if pmax and float(eff.get("purlin_sp") or 0) > pmax + 1e-6:
            out.append(f"ระยะแป/ระแนง: @{float(eff['purlin_sp']):.2f} → @{pmax:.2f} ม. (ตามวัสดุมุง)")
            s["purlin_sp"] = pmax
        break
    return out


#: the roof members the economy pass may make lighter (bending members), and the least depth (mm) each
#: keeps for practice (a purlin C75, the others C100); ดั้ง ขื่อ ตุ๊กตา (struts/ties) are left as chosen
ROOF_ECONOMY_MIN = {"purlin": 75, "rafter": 100, "ridge": 100, "hip": 100, "wallplate": 100}


def _depth_mm(name: str) -> float:
    import re
    mm = re.search(r"(\d+(?:\.\d+)?)×", name)
    return float(mm.group(1)) if mm else 0.0


def roof_economy(data, res) -> list:
    """The owner (9 Dec ข้อ 2 «โครงหลังคาเหล็กโตเกินจำเป็น»): every steel roof member set to the lightest
    section of its family that still carries every member of that kind (moment and deflection within
    the use limit), never shallower than ROOF_ECONOMY_MIN, single or double as it is laid now.
    Written to the settings; one line per change."""
    from core import wanic_advice as AD
    b_ = res["basis"]
    s = dict(data.get("settings") or {})
    by_key: dict = {}
    for m in res["members"]:
        if m.group != "roof" or " — " in m.name:
            continue
        key = AD.ROOF_KEYS.get(m.name.split(" ")[0])
        if key in ROOF_ECONOMY_MIN:
            by_key.setdefault(key, []).append(m)
    out = []
    for key, ms in by_key.items():
        if any(not m.ok for m in ms):
            continue                                   # failing: roof_fixes sizes it up instead
        common = None
        for m in ms:
            nd = (2,) if "(วางคู่)" in m.name else (1,)
            c = AD.roof_candidates(m, b_, doubles=nd, margin=0.95)   # 5 % margin: never on the edge
            if c is None:
                common = None
                break
            names = {n_.replace(" วางคู่", ""): kg for kg, n_, _h in c if _depth_mm(n_) >= ROOF_ECONOMY_MIN[key]}
            common = names if common is None else {n_: kg for n_, kg in common.items() if n_ in names}
        if not common:
            continue
        best = min(common, key=lambda n_: (common[n_], _depth_mm(n_)))
        from core import wanic_building as B_
        # review 29 Dec (C 150 rafters at 63 %): the section the roof is built with, the default too
        old = str(s.get(key) or B_.settings_of(data).get(key) or "")
        try:
            heavier = C.section(old)["kg_m"] > C.section(best)["kg_m"] + 1e-9
        except Exception:                              # noqa: BLE001 - timber or unknown: leave it
            heavier = False
        if heavier:
            s[key] = best
            out.append(f"{ms[0].name.split(' ')[0]}: {old} → {best} (เบาลง ยังผ่าน)")
    if out:
        data["settings"] = s
    return out


def _roof_steel_kg(data) -> float:
    """The rafters' and the purlins' steel, kg (their lines × their sections' kg/m; laid double counts twice)."""
    import math as _m
    from core import wanic_building as B
    s = B.settings_of(data)
    L = B.roof_lines(data) or {}
    kg = 0.0
    for key in ("rafter", "purlin"):
        try:
            w = float(C.section(str(s.get(key)))["kg_m"]) * (2 if s.get(f"dbl_{key}") else 1)
        except Exception:                              # noqa: BLE001 - timber or unknown
            return -1.0
        for el in L.get(key) or []:
            pts = el.get("path") if isinstance(el, dict) else el
            kg += w * sum(_m.dist(a, b) for a, b in zip(pts, pts[1:]))
    return kg


def roof_spacing(data) -> list:
    """จันทันและแป (owner 29 Dec «คุณสามารถจัดให้โปรแกรมทำระยะห่างได้เลย ตามแรงที่รับได้ ตามหลักวิศวกรรม อย่าให้วิบัติ
    และเป็นไปตาม วสท และตัวอย่างที่เคยสั่งให้»): the rafter and purlin spacings tried within the covering's own
    rules (C.COVER_RULES: the concrete tile's battens @ its pitch, rafters ≤ 1.00 m; a sheet's purlins ≤ its maker's)
    and the owner's (the minimal sets' rafters ≤ 0.80 m), each pair with the lightest sections that pass every roof
    member (ASD, the use limit — wanic_calc's roof checks); the pair with the least steel kept. One line per change."""
    from core import wanic_building as B
    s0 = B.settings_of(data)
    try:
        C.section(str(s0.get("rafter")))["kg_m"] and C.section(str(s0.get("purlin")))["kg_m"]
    except Exception:                                  # noqa: BLE001 - a timber roof keeps its spacing
        return []
    if not B.roof_lines(data) or s0.get("roof_slab"):
        return []
    from core import wanic_catalog as CAT
    name = str((CAT.ROOF_TILES.get(str(s0.get("tile") or ""), {}) or {}).get("name", ""))
    rule = next((r for r in C.COVER_RULES if r[0] in name), None)
    r_max = (rule[2] if rule and rule[2] else 1.20)
    if s0.get("minimal"):
        r_max = min(r_max, B.MINI_RAFTER_SP)
    sheet = B._is_sheet(s0.get("tile"))
    p_max = rule[3] if rule and rule[3] else 1.50
    rafters = [r for r in (0.60, 0.80, 1.00, 1.20) if r <= r_max + 1e-9]
    purlins = [p for p in (0.80, 1.00, 1.20, 1.50) if p <= p_max + 1e-9] if sheet else [float(s0["purlin_sp"])]
    keep = copy.deepcopy(data.get("settings") or {})
    best = None
    for r in rafters:
        for p_ in purlins:
            trial = copy.deepcopy(data)
            trial.setdefault("settings", {}).update(rafter_sp=r, purlin_sp=p_)
            for _k in range(4):
                res = C.analyse(trial)
                if not roof_fixes(trial, res) and not roof_economy(trial, C.analyse(trial)):
                    break
            res = C.analyse(trial)
            if any(not m.ok for m in res["members"] if m.group == "roof"):
                continue                               # never a roof member that fails
            kg = _roof_steel_kg(trial)
            if kg > 0 and (best is None or kg < best[0] - 1e-6):
                best = (kg, r, p_, copy.deepcopy(trial["settings"]))
    if best is None:
        return []
    kg0 = _roof_steel_kg(data)
    if kg0 <= 0 or best[0] >= kg0 - 1e-6:
        data["settings"] = keep
        return []
    data["settings"] = best[3]
    s1 = B.settings_of(data)
    tail = f"เหล็กจันทันและแป {kg0:,.0f} → {best[0]:,.0f} กก. (เบาลง ยังผ่าน)"
    out = []                                           # one line a member (the fail window's rows: จันทัน / แป)
    for word, key in (("จันทัน", "rafter"), ("แป", "purlin")):
        if s1.get(key) != s0.get(key) or abs(float(s1[f"{key}_sp"]) - float(s0[f"{key}_sp"])) > 1e-6:
            out.append(f"{word}: {s0.get(key)} @ {float(s0[f'{key}_sp']):.2f} → {s1.get(key)} @ "
                       f"{float(s1[f'{key}_sp']):.2f} ม. · {tail}")
    return out


#: the share of its strength a car port's footing / column is sized to (review 27 Dec: a light frame on its own
#: footings, wind-governed — 0.99 of the uplift and 0.89 of the column left no margin for the site)
CARPORT_USE = 0.90


def design_carport_footing(data, res) -> str:
    """The car port's footing grown in 5 cm steps (side to 2.00 m, then the depth to 1.50 m and the
    thickness to 0.40 m) until the soil pressure and the uplift both pass; "" when they already do."""
    from core import wanic_carport as CP
    bad = [m for m in res["members"] if m.group == "carport" and m.name.startswith("ฐานรากโรงจอดรถ")
           and m.ratio > CARPORT_USE]
    if not bad:
        return ""
    b_ = res["basis"]
    old = CP.foot(data)
    a, t, d = old
    s = data.setdefault("settings", {})

    def worst():
        return max((m.ratio for m in CP.checks(data, b_) if m.name.startswith("ฐานรากโรงจอดรถ")), default=0.0)
    for _ in range(80):
        s["carport_foot"] = [round(a, 2), round(t, 2), round(d, 2)]
        if worst() <= CARPORT_USE:
            break
        lift = any(m.name.endswith("แรงยกจากลม") and m.ratio > CARPORT_USE for m in CP.checks(data, b_))
        if lift and d < CP.FOOT_MAX[2] - 1e-9:
            d = round(d + 0.05, 2)                    # deeper: more soil holds it down
        elif a < CP.FOOT_MAX[0] - 1e-9:
            a = round(a + 0.05, 2)
        elif t < CP.FOOT_MAX[1] - 1e-9:
            t = round(t + 0.05, 2)
        else:
            break
    if (a, t, d) == tuple(old):
        s.pop("carport_foot", None)
        return ""
    return (f"ฐานรากโรงจอดรถ: {old[0]:.2f}×{old[0]:.2f}×{old[1]:.2f} ลึก {old[2]:.2f} → "
            f"{a:.2f}×{a:.2f}×{t:.2f} ม. ลึก {d:.2f} ม. (แรงดันดินและแรงยกจากลมผ่าน)")


def design_carport_column(data, res) -> str:
    """The car port's box column up the มอก. 107 sizes (CP.COL_SIZES) until it passes (owner 22 Dec «เสริมเหล็ก …
    หรือ ขยายหน้าตัด … ได้หรือไม่ ถ้าได้ ให้ทำได้เลย» — it said «ต้องแก้เอง» at 114 %); "" when it already does."""
    from core import wanic_carport as CP
    if not any(m.group == "carport" and m.name.startswith("เสาโรงจอดรถ") and m.ratio > CARPORT_USE
               for m in res["members"]):
        return ""
    b_ = res["basis"]
    old = CP.col(data)
    s = data.setdefault("settings", {})
    lim = CARPORT_USE * float(b_.get("max_use", 1.0) or 1.0)

    def worst():
        return max((m.ratio for m in CP.checks(data, b_) if m.name.startswith("เสาโรงจอดรถ")), default=0.0)
    for size in CP.COL_SIZES:
        if CP.box_kg(size[0], size[0], size[1]) < CP.box_kg(old[0], old[0], old[1]) - 1e-9:
            continue                                  # never lighter than it is
        s["carport_col"] = [size[0], size[1]]
        if worst() <= lim:
            break
    if tuple(CP.col(data)) == tuple(old):
        return ""
    return (f"เสาโรงจอดรถ: {CP.col_label(old)} → {CP.col_label(CP.col(data))} "
            f"(รับน้ำหนักและแรงลมผ่าน · ใช้ {worst() * 100:.0f} %)")


GB_LIGHT = {"top": "2-DB12", "bot": "3-DB12"}


def _heavy(sp) -> bool:
    bars = [R.parse_bar(sp.get(k)) for k in ("top", "bot")]
    return any(b_ and (b_.d >= 20 or b_.n >= 4) for b_ in bars)


def split_ground_beams(data) -> list:
    """Review 28 Dec (GB1 30×50 with 2-DB25 / 4-DB25 on every span, DB25 1,234 kg): the ground beams by span —
    the long spans keep the heavy mark as GB2, the short ones go back to a light GB1 and are sized again
    (DB12/DB16 first); kept only when everything still passes and it is lighter. The Thai lines."""
    from core import wanic_advice as AD
    from core import wanic_building as B
    from core import wanic_extra_checks as EX
    lib = B.library_of(data)
    E = B.elements(data)
    gbs = [b_ for b_ in E["beams"] if b_.get("level") == 0 and b_.get("mark")]
    marks = {b_["mark"] for b_ in gbs}
    if len(marks) != 1:
        return []
    mk = next(iter(marks))
    sp = lib.get(mk) or {}
    if not _heavy(sp):
        return []
    L = sorted({round(math.dist(b_["p0"], b_["p1"]), 2) for b_ in gbs})
    if len(L) < 2:
        return []
    cut = L[len(L) // 2 - 1] if len(L) > 2 else L[0]          # the shorter half (by length)
    whole = copy.deepcopy(data)                         # the trial touches footings, combined footings, columns …
    keep = {k: copy.deepcopy(data.get(k)) for k in ("library", "assign")}
    n2 = 2
    while f"GB{n2}" in lib:
        n2 += 1
    mk2 = f"GB{n2}"
    own = data.setdefault("library", {})
    own[mk2] = dict(sp, **GB_LIGHT)                    # both sized again from the light bars (DB12 → DB20)
    for b_ in gbs:
        if math.dist(b_["p0"], b_["p1"]) > cut + 1e-6:
            data.setdefault("assign", {})[B.span_key(0, b_["p0"], b_["p1"])] = mk2
    own[mk] = dict(own.get(mk) or {}, **GB_LIGHT, h=max(0.40, float(B.library_of(data)[mk].get("h", 0.4)) - 0.10))
    for _k in range(3):                                  # the frame on the lighter beams: sway, feet, details
        AD.apply_mark_fixes(data, rounds=4)
        ground_beam_fix(data)
        lateral_fix(data)
        design_footings(data, C.analyse(data))
        footing_bars(data, C.analyse(data))
        EX.fix(data)
        if not failing(C.analyse(data)) and not EX.fails(data):
            break

    def kg(d_):
        E_ = B.elements(d_)
        lb = B.library_of(d_)
        tot = 0.0
        for b_ in E_["beams"]:
            if b_.get("level") != 0:
                continue
            s_ = lb[b_["mark"]]
            a_ = sum((R.parse_bar(s_.get(k)).n * R.parse_bar(s_.get(k)).area) if R.parse_bar(s_.get(k)) else 0
                     for k in ("top", "bot"))
            tot += a_ * math.dist(b_["p0"], b_["p1"])
        return tot
    new_kg = kg(data)
    ok = not failing(C.analyse(data)) and not EX.fails(data)
    old_d = dict(data, **keep)
    if not ok or new_kg >= kg(old_d) - 1e-6:
        data.clear()                                     # every key back as it was, none left from the trial
        data.update(whole)
        return []
    lb = B.library_of(data)
    return [f"{m_} (คานคอดินแยกตามช่วง ≤ {cut:.2f} ม. / ยาวกว่า): {float(lb[m_]['b']) * 100:g}×{float(lb[m_]['h']) * 100:g} ซม. "
            f"บน {lb[m_].get('top')} ล่าง {lb[m_].get('bot')}" for m_ in (mk, mk2)]


def design(data, rounds: int = 8) -> dict:
    """Change ``data`` until every member passes. Returns {"lines": what
    changed (last word per mark), "failing": what still fails, "rounds"}."""
    from core import wanic_advice as AD
    from core import wanic_building as B
    # กำลังสำรอง (owner, 27 Nov): designed with the loads raised to 1/max_use — under the real
    # loads every member then uses at most max_use of its capacity
    fixed_in = C.repair_inputs(data)                # sizes typed wrong (a few cm, cm for m, blank) first
    data.pop("_lat_as", None)                       # the sway's bars found again on this model
    data.pop("_lat_foot", None)
    data.pop("_col_seen", None)
    calc0 = data.get("calc")
    data["calc"] = dict(calc0 or {}, _design=True)
    try:
        out = _design(data, rounds)
        out["lines"] = fixed_in + list(out.get("lines") or [])
    finally:
        if calc0 is None:
            data.pop("calc", None)
        else:
            data["calc"] = calc0
    out["res"] = C.analyse(data)
    # a column under the real loads: with less P it takes less M (tension governs), so the share of its
    # strength need not fall with the loads raised for the reserve — checked again on the real loads
    for _k in range(3):
        bad = [m for m in failing(out["res"]) if m.group == "column"]
        if not bad:
            break
        lim = min(float(getattr(m, "limit", 1.0) or 1.0) for m in bad)
        lines = design_columns(data, out["res"], target=0.98 * lim)
        for line in lines:
            mk = line.split(" ", 1)[0]
            out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
        out["res"] = C.analyse(data)
    # a pile cap just over its piles under the real loads (the columns resized after the caps were sized,
    # 15 Dec: 1.001 on 2-storey sample houses) — the caps sized again on the loads as they now are
    for _k in range(2):
        bad = [m for m in failing(out["res"]) if m.group == "footing" and "เข็ม" in m.name]
        if not bad:
            break
        lines = design_pile_footings(data, out["res"])
        if not lines:
            break
        for line in lines:
            mk = line.split(" ", 1)[0]
            out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
        out["res"] = C.analyse(data)
    # ฐานรากโรงจอดรถ (owner, 16 Dec «แก้ไขให้ผ่าน … ออโต้»): wider for the soil, deeper and wider for
    # the wind's lift, until both pass
    line = design_carport_column(data, out["res"])
    if line:
        out["lines"] = [w for w in out["lines"] if not w.startswith("เสาโรงจอดรถ")] + [line]
        out["res"] = C.analyse(data)
    line = design_carport_footing(data, out["res"])
    if line:
        out["lines"] = [w for w in out["lines"] if not w.startswith("ฐานรากโรงจอดรถ")] + [line]
        out["res"] = C.analyse(data)
    if any(m.name.startswith(UPPER) for m in failing(out["res"])):
        _clear_upper(data)
        out["lines"] = [w for w in out["lines"] if not w.startswith(UPPER)]
        out["res"] = C.analyse(data)
        # the upper storeys now stand on the ground floor's marks: those sized again with the upper
        # columns' own moments in (20 Dec, WSD: an upper column at 1.63 on the ground point's bars)
        for _k in range(3):
            bad = [m for m in failing(out["res"]) if m.group == "column"]
            if not bad:
                break
            lim = min(float(getattr(m, "limit", 1.0) or 1.0) for m in bad)
            for line in design_columns(data, out["res"], target=0.98 * lim):
                mk = line.split(" ", 1)[0]
                out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
            out["res"] = C.analyse(data)
    # the mesh last of all: a cap resized above came back on its old bars (22 Dec, fs SD40 1,700: DPT-383 F7
    # 13 bars where 16 are needed)
    for _k in range(3):
        if not any(m.group == "footing" for m in failing(out["res"])):
            break
        fb = (design_pile_footings(data, out["res"]) if B.foundation_mode(data) == "pile" else [])
        if fb:
            out["res"] = C.analyse(data)
        fb += footing_bars(data, out["res"])
        if not fb:
            break
        for line in fb:
            mk = line.split(" ", 1)[0]
            out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
        out["res"] = C.analyse(data)
    # the detailing of step 8 last (bar spacing in a section, the least mesh) — then the calculation again,
    # the changed marks are never weaker (the same steel or more, a larger section)
    dl_ = detail_fix(data)
    if dl_:
        out["lines"] = list(out["lines"]) + dl_
        out["res"] = C.analyse(data)
    # the footings' last mesh / detailing change what the stumps carry (24 Dec, item 21: PC2 at 1.018 after
    # the mesh pass) — a column or stump left failing by them is sized again, then the mesh checked on it
    for _k in range(3):
        bad = [m for m in failing(out["res"]) if m.group == "column"]
        if not bad:
            break
        lim = min(float(getattr(m, "limit", 1.0) or 1.0) for m in bad)
        fb = design_columns(data, out["res"], target=0.98 * lim)
        fb += footing_bars(data, C.analyse(data))
        for line in fb:
            mk = line.split(" ", 1)[0]
            out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
        out["res"] = C.analyse(data)
    if not lateral_bad(data)[0] and not lateral_bad(data)[1]:
        out["lines"] = [w for w in out["lines"] if not w.startswith("แรงลม/แผ่นดินไหวของจังหวัดยังเกิน")]
    # the checks that are not a member card (review 28 Dec): the footing's dowels, the walls out of plane, the
    # torsion — fixed on the model, then whatever is left told with the members
    from core import wanic_extra_checks as EX
    try:
        xl = EX.fix(data)
    except Exception:                                    # noqa: BLE001 — the members' design stands
        xl = []
    try:
        xl += split_ground_beams(data)
    except Exception:                                    # noqa: BLE001 — one GB mark stays
        pass
    if xl:
        out["lines"] = list(out["lines"]) + xl
        out["res"] = C.analyse(data)
        # a thicker footing, the wall bands' weight: a column, stump or mesh left over by them sized again
        for _k in range(3):
            bad = [m for m in failing(out["res"]) if m.group in ("column", "footing")]
            if not bad:
                break
            fb = []
            col_ = [m for m in bad if m.group == "column"]
            if col_:
                lim = min(float(getattr(m, "limit", 1.0) or 1.0) for m in col_)
                fb += design_columns(data, out["res"], target=0.98 * lim)
            res_ = C.analyse(data)
            fb += design_footings(data, res_) if any(m.group == "footing" for m in failing(res_)) else []
            fb += footing_bars(data, C.analyse(data))
            if not fb:
                break
            for line in fb:
                mk = line.split(" ", 1)[0]
                out["lines"] = [w for w in out["lines"] if w.split(" ", 1)[0] != mk] + [line]
            out["res"] = C.analyse(data)
    out["failing"] = failing(out["res"])
    try:
        out["extra"] = EX.fails(data)
    except Exception:                                    # noqa: BLE001
        out["extra"] = []
    data.pop("_lat_as", None)
    data.pop("_lat_foot", None)
    data.pop("_col_seen", None)
    return out


BARS_SEP = " · เหล็ก "


def _footing_word(words: dict, line: str) -> None:
    """The bars line of a footing mark kept WITH its size line, never in place of it: the
    owner reads «F1 กว้าง 1.60 × 1.60 หนา 0.35 · เหล็ก DB12@0.145 …», not only the bars of a
    footing that was also made larger."""
    mk = line.split(" ", 1)[0]
    prev = words.get(mk, "")
    if "ฐานราก): กว้าง" in prev or "ฐานรากบนเสาเข็ม): เข็ม" in prev:
        words[mk] = prev.split(BARS_SEP, 1)[0] + BARS_SEP + line.split(": ", 1)[-1]
    else:
        words[mk] = line


def _design(data, rounds: int = 8) -> dict:
    from core import wanic_advice as AD
    from core import wanic_building as B
    before = copy.deepcopy(B.library_of(data))
    words = {}
    if str(data.get("foundation") or "auto") == "auto":
        data.pop("foundation_auto", None)            # the soil decides again on these loads
    res = C.analyse(data)
    n = 0
    for n in range(1, rounds + 1):
        for line in design_footings(data, res) + design_columns(data, C.analyse(data)) + fire_sizes(data):
            words[line.split(" ", 1)[0]] = line
        for line in footing_bars(data, C.analyse(data)):
            _footing_word(words, line)
        for line in AD.apply_mark_fixes(data, rounds=3):
            mk = line.split(" ", 1)[0]
            if mk not in words or not mk.startswith(("F", "C", "PC")):
                words[mk] = line
        res = C.analyse(data)
        for line in roof_fixes(data, res):                  # อกไก่ แป จันทัน …: section / วางคู่
            words[line.split(":", 1)[0]] = line
        # คานอิสระ (owner, 2 Dec «ให้รับน้ำหนักได้ด้วย»): each sized on its own after the frame
        from core import wanic_free as FR
        for line in FR.free_fixes(data, C.analyse(data)["basis"]):
            words[line.split(":", 1)[0]] = line
        for line in torsion_fix(data):                      # พื้นยื่น: the holding beam's torsion (17 Dec)
            words[line.split(" ", 1)[0] + " แรงบิด"] = line
        res = C.analyse(data)
        if not failing(res):
            break
    # ค2 (owner, 3 Dec): a storey that sways more than the code allows (drift Δ ≤ 0.020 / 0.015 / 0.010 hs,
    # θ ≤ θmax) — the columns made stiffer until it does not, then the frame designed again on them
    dl = []
    for _lat in range(3):                     # the gravity re-run below must not undo the sway's sizes
        more = drift_fix(data) + lateral_fix(data) + ground_beam_fix(data)
        if not more:
            break
        dl += more
        for line in more:
            words[line.split(" ", 1)[0]] = line
        for _k in range(3):
            for line in design_footings(data, C.analyse(data)) + design_columns(data, C.analyse(data)):
                if line.split(" ", 1)[0] not in words or not line.split(" ", 1)[0].startswith("C"):
                    words[line.split(" ", 1)[0]] = line
            for line in AD.apply_mark_fixes(data, rounds=3):
                words.setdefault(line.split(" ", 1)[0], line)
            res = C.analyse(data)
            if not failing(res):
                break
    # ข้อ 2 (owner, 9 Dec): the roof steel made as light as still passes, then checked again — a lighter
    # roof is a lighter load on the walls/beams too, so the frame is never left failing by it
    eco = roof_spacing(data) + roof_economy(data, C.analyse(data))
    if eco:
        for line in eco:
            words[line.split(":", 1)[0]] = line
        for _k in range(3):
            res = C.analyse(data)
            fx = roof_fixes(data, res)
            for line in fx:
                words[line.split(":", 1)[0]] = line
            if not fx:
                break
        res = C.analyse(data)
    if B.foundation_mode(data) == "pile":
        # the pile caps once more on the final loads: the pile count and the cap's size agree
        for line in design_pile_footings(data, res):
            words[line.split(" ", 1)[0]] = line
        for line in footing_bars(data, C.analyse(data)):
            _footing_word(words, line)
        res = C.analyse(data)
    bad0 = {m.name.split(" ", 1)[-1] for m in failing(C.analyse(data))}
    for line in upper_columns(data):
        words[line.split(" ", 1)[0]] = line
    res = C.analyse(data)
    if any(m.name.split(" ", 1)[-1] not in bad0 for m in failing(res)):   # never worse: back to one section
        _clear_upper(data)
        words.pop(f"{UPPER}1", None)
        res = C.analyse(data)
    if failing(res):
        # review 29 Dec (item 21): a member widened late (a ground beam made as wide as the grown columns) has
        # its bars and stirrups fixed once more, then the columns and footings checked on it
        for _k in range(3):
            for line in design_columns(data, C.analyse(data)) + design_footings(data, C.analyse(data)):
                words[line.split(" ", 1)[0]] = line
            for line in AD.apply_mark_fixes(data, rounds=3):
                words[line.split(" ", 1)[0]] = line
            for line in footing_bars(data, C.analyse(data)):
                _footing_word(words, line)
            res = C.analyse(data)
            if not failing(res):
                break
    after = B.library_of(data)
    changed = [mk for mk in after if before.get(mk) != after[mk]]
    lines = [words[mk] for mk in sorted(words) if mk in after and (mk in changed or mk not in before)]
    lines += [w for mk, w in words.items() if mk not in after]          # the stairs, and words for no mark
    return {"lines": lines, "failing": failing(res), "rounds": n, "res": res}
