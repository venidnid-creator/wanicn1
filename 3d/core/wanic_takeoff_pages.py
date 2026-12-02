# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ (owner, 2 Dec): behind every plan of the set a page «รายการวัสดุที่
ถอดได้ — <the plan>» — what the program took off for the things on that plan: every mark (คาน กี่เบอร์ แต่ละเบอร์
จำนวน ยาวรวม คอนกรีต ไม้แบบ เหล็ก), then the BOQ lines of those works with their quantities and the total,
the lines still without a price marked — so the user sees what is there, what is missing and what to add.

One source: the take-off (R.takeoff, Q.compute) the BOQ itself prints.
"""
from __future__ import annotations

import math

#: a plan → the BOQ groups its works fall in
PLAN_GROUPS = (("แปลนฐานราก", ("earth", "column")),
               ("แปลนคาน", ("beam", "rebar")),
               ("แปลนโครงหลังคา", ("roof",)),
               ("แปลนหลังคา", ("roof",)),
               ("แปลนพื้น", ("slab", "wall", "opening", "finish", "stair")),
               ("แปลนระบบสุขาภิบาล", ("sanitary", "plumbing")),
               ("แปลนไฟฟ้า", ("electric",)),
               ("แปลนเต้ารับ", ("electric",)),
               ("ผังบริเวณ", ("prep", "external", "misc")),
               ("ตำแหน่งเครื่องปรับอากาศ", ("hvac",)))


def boq_lines(title, cache) -> list:
    """The BOQ lines of the works on the plan ``title`` (a beam plan: its own level's beams)."""
    gs = groups_of(title)
    n = cache.E["n"]
    lines = [ln for ln in cache.q["lines"] if ln["group"] in gs]
    if title.startswith("แปลนคาน"):
        lvl = _level_of(title, n)
        word = "คอดิน" if lvl == 0 else "หลังคา" if lvl == n else None

        def mine(ln):
            dsc = ln["desc"]
            if ln["group"] != "beam" or "อิสระ" in dsc:
                return True
            if word:
                return word in dsc
            return "คอดิน" not in dsc and "หลังคา" not in dsc
        lines = [ln for ln in lines if mine(ln)]
    return lines


def groups_of(title: str) -> tuple:
    for word, gs in PLAN_GROUPS:
        if title.startswith(word):
            return gs
    return ()


def _level_of(title: str, n: int):
    """The beam level a «แปลนคาน…» sheet draws."""
    if "คอดิน" in title:
        return 0
    if "หลังคา" in title:
        return n
    for k in range(2, n + 1):
        if f"ชั้น {k}" in title:
            return k - 1
    return None


def _floor_of(title: str):
    import re
    m = re.search(r"ชั้น (\d+)", title)
    return int(m.group(1)) - 1 if m else None


class Cache:
    """The take-off once for the whole set."""

    def __init__(self, data, E):
        from core import wanic_quantities as Q
        from core import wanic_rc as R
        self.data, self.E = data, E
        self.tk = R.takeoff(E)
        self.q = Q.compute(data)


def _area3(pts) -> float:
    """The area of a 3-D polygon (the roof's slope area)."""
    n = len(pts)
    if n < 3:
        return 0.0
    sx = sy = sz = 0.0
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        sx += (a[1] - b[1]) * (a[2] + b[2])
        sy += (a[2] - b[2]) * (a[0] + b[0])
        sz += (a[0] - b[0]) * (a[1] + b[1])
    return math.sqrt(sx * sx + sy * sy + sz * sz) / 2


def _grid_ref(E, xa, xb, ya, yb) -> str:
    """«1-2 / A-B»: the grid lines round a piece (owner, 2 Dec — where it is in the building)."""
    from core import wanic_drawings as D
    xs, ys = D.grids(E)

    def near(vals, v):
        return min(range(len(vals)), key=lambda i: abs(vals[i] - v)) if vals else 0
    i0, i1 = sorted((near(xs, xa), near(xs, xb)))
    j0, j1 = sorted((near(ys, ya), near(ys, yb)))
    xr = f"{i0 + 1}" if i0 == i1 else f"{i0 + 1}-{i1 + 1}"
    yr = D.axis_name(j0) if j0 == j1 else f"{D.axis_name(j0)}-{D.axis_name(j1)}"
    return f"{xr} / {yr}"


def key_plan(sh, E, box, kind, floor=0, level=None, marks=None):
    """A small plan of the building in ``box`` (paper mm): the grid with its bubbles, the rooms, and the
    pieces of this page — the rooms numbered as the table (kind "floor"), the beams of the level with
    their marks ("beam"), the footings with theirs ("footing")."""
    from core import wanic_building as B
    from core import wanic_drawings as D
    bx0, by0, bx1, by1 = box
    xs, ys = D.grids(E)
    if not xs or not ys:
        return
    gx0, gx1, gy0, gy1 = xs[0], xs[-1], ys[0], ys[-1]
    ex = [gx0 - 0.6, gx1 + 0.6]
    ey = [gy0 - 0.6, gy1 + 0.6]
    if kind == "roof":                                        # the eaves stand out past the grid
        for pg in (B.roof_lines(E["_data"]) or {}).get("skin") or []:
            ex += [q[0] for q in pg]
            ey += [q[1] for q in pg]
    if kind == "beam":
        from core import wanic_free as FR_
        for bm in FR_.free_of(E["_data"])["beams"]:
            ex += [q[0] for q in bm["pts"]]
            ey += [q[1] for q in bm["pts"]]
    ex0, ex1, ey0, ey1 = min(ex), max(ex), min(ey), max(ey)
    legend_w = 45.0 if kind == "roof" else 0.0
    k = min((bx1 - bx0 - 30 - legend_w) / max(ex1 - ex0, 1.0), (by1 - by0 - 36) / max(ey1 - ey0, 1.0))
    ox = bx0 + 15 + ((bx1 - bx0 - 30 - legend_w) - (ex1 - ex0) * k) / 2 + (gx0 - ex0) * k
    oy = by0 + 12 + ((by1 - by0 - 36) - (ey1 - ey0) * k) / 2 + (gy0 - ey0) * k

    def v(x, y):
        return (ox + (x - gx0) * k, oy + (y - gy0) * k)
    sh.rect(bx0, by0, bx1, by1, "frame", 0.25)
    sh.text((bx0 + 3, by1 - 5), "ตำแหน่งในอาคาร (รูปแปลน)", 2.6, "left", "text", True)
    for i, x in enumerate(xs):
        sh.line(v(x, ey0), v(x, ey1), "grid", 0.13, True)
        c = v(x, ey1)
        sh.circle((c[0], c[1] + 2.6), 2.4, "grid", 0.2)
        sh.text((c[0], c[1] + 1.8), str(i + 1), 2.0, "center", "grid")
    for j, y in enumerate(ys):
        sh.line(v(ex0, y), v(ex1, y), "grid", 0.13, True)
        c = v(ex0, y)
        sh.circle((c[0] - 2.6, c[1]), 2.4, "grid", 0.2)
        sh.text((c[0] - 2.6, c[1] - 0.8), D.axis_name(j), 2.0, "center", "grid")
    rooms = [sl["room"] for sl in E["slabs"] if sl["floor"] == floor] or \
        [r for f in E["floors"][:1] for r in f["rooms"]]
    for rm in rooms:
        pts = [v(*q) for q in B.room_corners(rm)]
        sh.poly(pts, "wall", 0.25)
    if kind == "floor":
        s_ = B.settings_of(E["_data"])
        for si, e in enumerate(E["stairs"]):
            if e["floor"] != floor:
                continue
            rect = [v(q[0], q[1]) for q in B.stair_rect(e["st"], s_)]
            sh.poly(rect, "struct", 0.4)
            sh.line(rect[0], rect[2], "struct", 0.15)
            c_ = ((rect[0][0] + rect[2][0]) / 2, (rect[0][1] + rect[2][1]) / 2)
            sh.text((c_[0], c_[1] + 1.5), f"ST.{si + 1}", 2.0, "center", "struct", True)
        for i, sl in enumerate((s_ for s_ in E["slabs"] if s_["floor"] == floor), 1):
            rm = sl["room"]
            pts = [v(*q) for q in B.room_corners(rm)]
            sh.fill(pts, "hatch", 0.92)
            sh.poly(pts, "wall", 0.3)
            c = v(float(rm["x"]) + float(rm["w"]) / 2, float(rm["y"]) + float(rm["d"]) / 2)
            sh.circle(c, 2.6, "text", 0.3)
            sh.text((c[0], c[1] - 0.9), str(i), 2.2, "center", "text", True)
            lab = f"{sl['mark']} {rm.get('name') or ''}"
            if float(rm["w"]) * k >= len(lab) * 1.15:           # a small room: the number says it
                sh.text((c[0], c[1] - 5.2), lab, 1.8, "center")
            else:
                sh.text((c[0], c[1] - 5.2), sl["mark"], 1.8, "center")
    elif kind == "beam":
        from core import wanic_free as FR
        H_ = E["H"]
        for bm in FR.free_of(E["_data"])["beams"]:
            z_ = float(bm["pts"][0][2])
            if level is not None and abs(z_ - level * H_) > 0.3 and abs(z_ - (level + 1) * H_) > 0.3:
                continue
            pts_ = [v(q[0], q[1]) for q in bm["pts"]]
            for a_, b_ in zip(pts_, pts_[1:]):
                sh.line(a_, b_, "roof", 0.9, True)
            m_ = ((pts_[0][0] + pts_[-1][0]) / 2, (pts_[0][1] + pts_[-1][1]) / 2)
            vert_ = abs(pts_[0][0] - pts_[-1][0]) < abs(pts_[0][1] - pts_[-1][1])
            sh.text((m_[0] + (1.5 if vert_ else 0.0), m_[1] + (0.0 if vert_ else 1.4)),
                    f"{bm.get('mark') or 'B1'} {'คานยื่น' if bm.get('cant') else 'คานอิสระ'}", 2.0,
                    "left" if vert_ else "center", "roof", True)
        for e in E["beams"]:
            if level is not None and e["level"] != level:
                continue
            a, b = v(*e["p0"]), v(*e["p1"])
            sh.line(a, b, "struct", 0.9)
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            vert = abs(a[0] - b[0]) < abs(a[1] - b[1])
            sh.text((m[0] + (1.5 if vert else 0), m[1] + (0 if vert else 1.2)), e["mark"], 1.8,
                    "left" if vert else "center", "struct", True)
    elif kind == "roof":
        L = B.roof_lines(E["_data"]) or {}
        legend_rows = []
        for pg in L.get("skin") or []:
            sh.poly([v(q[0], q[1]) for q in pg], "roof", 0.25)
        for key, w_, lab in (("purlin", 0.12, "แป"), ("rafter", 0.15, "จันทัน"), ("plate", 0.4, "อะเส"),
                             ("hip", 0.6, "ตะเฆ่สัน"), ("valleys", 0.6, "ตะเฆ่ราง"), ("ridge", 0.8, "อกไก่")):
            first = True
            for it in L.get(key) or []:
                path = it["path"] if isinstance(it, dict) else it
                for a_, b_ in zip(path, path[1:]):
                    sh.line(v(a_[0], a_[1]), v(b_[0], b_[1]), "struct", w_)
                first = False
            if not first:                                     # the legend: each kind its line weight
                ly = by1 - 14 - 6 * sum(1 for _ in legend_rows)
                legend_rows.append(key)
                sh.line((bx1 - legend_w, ly), (bx1 - legend_w + 12, ly), "struct", w_)
                sh.text((bx1 - legend_w + 14, ly - 0.8), lab, 2.2, "left", "struct", True)
    elif kind == "footing":
        lib = E["lib"]
        for c in E["columns"]:
            if c.get("floor", 0) != 0:
                continue
            sp = lib.get(c["mark"], {})
            hb = float(sp.get("b", 0.2)) / 2
            q0, q1 = v(c["x"] - hb, c["y"] - hb), v(c["x"] + hb, c["y"] + hb)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.3)
        for f in E["footings"]:
            sp = lib.get(f["mark"], {})
            npl = int(float(sp.get("piles") or 0))
            if npl:
                w = float(sp.get("w", 1.0)) / 2 * 0.6
                l_ = float(sp.get("l", sp.get("w", 1.0))) / 2 * 0.6
                pts_ = [(f["x"] - w, f["y"] - l_), (f["x"] + w, f["y"] + l_), (f["x"] - w, f["y"] + l_),
                        (f["x"] + w, f["y"] - l_), (f["x"], f["y"])][:npl] if npl <= 5 else \
                    [(f["x"] + w * math.cos(2 * math.pi * i / npl), f["y"] + l_ * math.sin(2 * math.pi * i / npl))
                     for i in range(npl)]
                for px, py in pts_:
                    sh.circle(v(px, py), 0.9, "struct", 0.25)
    if kind == "footing":
        for f in E["footings"]:
            sp = lib.get(f["mark"], {})
            w = float(sp.get("w", 1.0)) / 2
            l_ = float(sp.get("l", sp.get("w", 1.0))) / 2
            q0, q1 = v(f["x"] - w, f["y"] - l_), v(f["x"] + w, f["y"] + l_)
            sh.rect(q0[0], q0[1], q1[0], q1[1], "struct", 0.35)
            sh.text((q1[0] + 0.8, q1[1] - 2.0), f["mark"], 1.8, "left", "struct", True)


def page(sh, cache, title):
    """Draw the take-off page of the plan ``title``."""
    from core import wanic_building as B_
    from core import wanic_drawings as D
    from core import wanic_quantities as Q
    E, tk, q = cache.E, cache.tk, cache.q
    lib = E["lib"]
    x0, y0, x1, y1 = D.drawing_area()
    sh.scale = "-"
    y = y1 - 6
    sh.text((x0 + 4, y), f"รายการวัสดุที่โปรแกรมถอดได้จาก «{title}»", 4.0, "left", "text", True)
    y -= 6
    sh.text((x0 + 4, y), "ใช้ตรวจว่ารายการใดถอดได้แล้ว รายการใดยังขาด และจะเพิ่มรายการใดได้อีก "
                         "(ปริมาณเดียวกับ BOQ และรายการคำนวณ · เพิ่มรายการเองได้ที่ «BOQ ▸ เพิ่มรายการ»)", 2.3)
    y -= 8
    W = x1 - x0 - 8
    rows = []
    gs = groups_of(title)
    n = E["n"]
    # 1. every mark on this plan
    if title.startswith("แปลนคาน"):
        lvl = _level_of(title, n)
        by = {}
        for e in E["beams"]:
            if lvl is not None and e["level"] != lvl:
                continue
            L = math.hypot(e["p1"][0] - e["p0"][0], e["p1"][1] - e["p0"][1])
            r = by.setdefault(e["mark"], [0, 0.0])
            r[0] += 1
            r[1] += L
        for mk, (cnt, L) in sorted(by.items()):
            sp = lib.get(mk, {})
            b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
            where = sorted({_grid_ref(E, e["p0"][0], e["p1"][0], e["p0"][1], e["p1"][1]) for e in E["beams"]
                            if e["mark"] == mk and (lvl is None or e["level"] == lvl)})
            rows.append((str(len(rows) + 1), mk, f"{b:g}×{h:g}", f"{cnt}", f"{L:,.2f}", f"{b * h * L:,.3f}",
                         f"{(b + 2 * h) * L:,.2f}", f"{(tk['by_mark'].get(mk) or {}).get('kg', 0.0):,.1f}",
                         f"บน {sp.get('top', '-')} ล่าง {sp.get('bot', '-')} ปลอก {sp.get('stir', '-')}",
                         ", ".join(where[:2]) + (f" และอีก {len(where) - 2} แห่ง" if len(where) > 2 else "")))
        from core import wanic_free as FR
        H_ = E["H"]
        for i, bm in enumerate(FR.free_of(cache.data)["beams"]):        # คานอิสระ / คานยื่น of this level
            z_ = float(bm["pts"][0][2])
            if lvl is not None and abs(z_ - lvl * H_) > 0.3 and abs(z_ - (lvl + 1) * H_) > 0.3:
                continue
            sp = FR.spec_of(bm, lib, "B1")
            b_, h_ = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
            L_ = FR.length3(bm["pts"])
            p0, p1 = bm["pts"][0], bm["pts"][-1]
            rows.append((str(len(rows) + 1), f"{bm.get('mark') or 'B1'} {'ยื่น' if bm.get('cant') else 'อิสระ'}",
                         f"{b_:g}×{h_:g}", "1", f"{L_:,.2f}", f"{b_ * h_ * L_:,.3f}", f"{(b_ + 2 * h_) * L_:,.2f}", "-",
                         f"บน {sp.get('top', '-')} ล่าง {sp.get('bot', '-')}", _grid_ref(E, p0[0], p1[0], p0[1], p1[1])))
        head = "คาน และคานอิสระ/คานยื่น (แต่ละเบอร์)"
    elif title.startswith("แปลนฐานราก"):
        by = {}
        for f in E["footings"]:
            by[f["mark"]] = by.get(f["mark"], 0) + 1
        for s_ in E["stumps"]:
            by[s_["mark"]] = by.get(s_["mark"], 0) + 1
        for mk, cnt in sorted(by.items()):
            sp = lib.get(mk, {})
            rec = tk["by_mark"].get(mk) or {}
            size = f"{float(sp.get('w', sp.get('b', 0))):g}×{float(sp.get('l', sp.get('w', sp.get('h', 0)))):g}" \
                   + (f"×{float(sp['t']):g}" if "t" in sp else "") + " ม."
            pos = sorted({_grid_ref(E, f_["x"], f_["x"], f_["y"], f_["y"]) for f_ in E["footings"] + E["stumps"]
                          if f_["mark"] == mk})
            rows.append((str(len(rows) + 1), mk, size, f"{cnt}", "-", f"{rec.get('concrete', 0.0):,.3f}", "-",
                         f"{rec.get('kg', 0.0):,.1f}", str(sp.get("bars") or sp.get("main") or "-"),
                         ", ".join(pos[:2]) + (f" และอีก {len(pos) - 2} แห่ง" if len(pos) > 2 else "")))
        for mk in sorted({f["mark"] for f in E["footings"]}):            # เสาเข็ม
            sp = lib.get(mk, {})
            npl = int(float(sp.get("piles") or 0))
            if npl:
                nf = sum(1 for f in E["footings"] if f["mark"] == mk)
                pl = float(sp.get("pile_len") or 6.0)
                pb = float(sp.get("pile_b") or 0.18)
                pos = sorted({_grid_ref(E, f_["x"], f_["x"], f_["y"], f_["y"]) for f_ in E["footings"] if f_["mark"] == mk})
                rows.append((str(len(rows) + 1), f"เข็ม {mk}", str(sp.get("pile_name") or f"{pb:g}×{pb:g}×{pl:g} ม."),
                             f"{npl * nf}", f"{npl * nf * pl:,.2f}", "-", "-", "-", f"{npl} ต้น/ฐาน",
                             ", ".join(pos[:2]) + (f" และอีก {len(pos) - 2} แห่ง" if len(pos) > 2 else "")))
        cols_ = {}
        for c in E["columns"]:                                          # เสา ทุกชั้น
            r = cols_.setdefault((c["mark"], c.get("floor", 0)), [0, 0.0])
            r[0] += 1
            r[1] += float(c["z1"]) - float(c["z0"])
        for (mk, fl), (cnt, Lc) in sorted(cols_.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            sp = lib.get(mk, {})
            b_, h_ = float(sp.get("b", 0.2)), float(sp.get("h", sp.get("b", 0.2)))
            rows.append((str(len(rows) + 1), f"{mk} ชั้น {fl + 1}", f"{b_:g}×{h_:g}", f"{cnt}", f"{Lc:,.2f}",
                         f"{b_ * h_ * Lc:,.3f}", f"{2 * (b_ + h_) * Lc:,.2f}", "-",
                         f"{sp.get('main', '-')} ปลอก {sp.get('tie', '-')}", "ทุกจุดตัดกริดที่มีเสา"))
        head = "เสาเข็ม ฐานราก ตอม่อ และเสา (แต่ละเบอร์)"
    elif title.startswith("แปลนพื้น"):
        k = _floor_of(title) or 0
        for sl in (s_ for s_ in E["slabs"] if s_["floor"] == k):
            rm = sl["room"]
            a = float(rm["w"]) * float(rm["d"])
            sp = lib.get(sl["mark"], {})
            rows.append((str(len(rows) + 1), sl["mark"], f"{rm.get('name') or ''} {float(rm['w']):g}×{float(rm['d']):g}",
                         "1", f"{a:,.2f}", f"{a * float(sp.get('t', 0.1)):,.3f}", "-", "-", str(sp.get("bars") or "-"),
                         _grid_ref(E, float(rm["x"]), float(rm["x"]) + float(rm["w"]),
                                   float(rm["y"]), float(rm["y"]) + float(rm["d"]))))
        from core import wanic_stair as ST
        bars_st = ST.bar_pieces(cache.data)
        for si, e in enumerate(E["stairs"]):
            if e["floor"] != k:
                continue
            kg = sum(pc["bar"].kg_m * pc["length"] * pc["count"] for pc in bars_st if pc["stair"] == si)
            rect = B_.stair_rect(e["st"], B_.settings_of(cache.data))
            xs_ = [q[0] for q in rect]
            ys_ = [q[1] for q in rect]
            lay = B_.stair_layout(e["st"], B_.settings_of(cache.data))
            rows.append((str(len(rows) + 1), f"ST.{si + 1}", f"บันได {len(lay['flights'])} ช่วง กว้าง {lay['w']:g}",
                         "1", "-", "-", "-", f"{kg:,.1f}", f"{e['st'].get('bars') or ST.params(B_.settings_of(cache.data))['stair_bars']}",
                         _grid_ref(E, min(xs_), max(xs_), min(ys_), max(ys_))))
        head = "พื้น ห้อง และบันได (แต่ละรายการ)"
    elif title.startswith(("แปลนหลังคา", "แปลนโครงหลังคา")):
        from core import wanic_calc as C
        L = B_.roof_lines(cache.data) or {}
        st_ = B_.settings_of(cache.data)
        names = (("ridge", "อกไก่", "ridge"), ("hip", "ตะเฆ่สัน", "hip"), ("valleys", "ตะเฆ่ราง", "hip"),
                 ("rafter", "จันทัน", "rafter"), ("purlin", "แป", "purlin"), ("post", "ดั้ง", "post"),
                 ("plate", "อะเส", "wallplate"), ("tie", "ขื่อ", "tiebeam"), ("strut", "ตุ๊กตา", "strut"),
                 ("brace", "ค้ำยัน", "strut"))
        for key, th, skey in names:
            segs = []
            for it in L.get(key) or []:
                path = it["path"] if isinstance(it, dict) else it
                segs.append(sum(math.dist(a_, b_) for a_, b_ in zip(path, path[1:])))
            if not segs:
                continue
            sec = str(st_.get(skey) or "")
            dbl = 2 if st_.get(f"dbl_{skey}") or (key == "valleys" and st_.get("dbl_valley")) else 1
            try:
                kgm = C.section(sec)["kg_m"] * dbl
            except Exception:                              # noqa: BLE001 - timber or unknown
                kgm = 0.0
            Lt = sum(segs)
            rows.append((str(len(rows) + 1), th, sec + (" วางคู่" if dbl == 2 else ""), f"{len(segs)}", f"{Lt:,.2f}",
                         "-", "-", f"{kgm * Lt:,.1f}" if kgm else "-", f"{kgm:,.2f} กก./ม." if kgm else "-",
                         "ดูรูปแปลนด้านล่าง"))
        skin = sum(abs(_area3(pg)) for pg in L.get("skin") or [])
        eave = sum(math.dist(a_, b_) for a_, b_ in (L.get("eave") or []))
        if skin:
            rows.append((str(len(rows) + 1), "หลังคา", str(st_.get("roofing") or st_.get("roof_sheet") or "วัสดุมุง"),
                         "1", f"{skin:,.2f} ตร.ม.", "-", "-", "-", "พื้นที่ตามความลาด", "ทั้งหลัง"))
        if eave:
            rows.append((str(len(rows) + 1), "เชิงชาย/รางน้ำ", "-", "-", f"{eave:,.2f}", "-", "-", "-", "ยาวตามชายคา",
                         "รอบอาคาร"))
        head = "โครงหลังคาและหลังคา (แต่ละชนิด)"
    else:
        head = ""
    kind = "floor" if title.startswith("แปลนพื้น") else "beam" if title.startswith("แปลนคาน") else \
        "footing" if title.startswith("แปลนฐานราก") else \
        "roof" if title.startswith(("แปลนหลังคา", "แปลนโครงหลังคา")) else ""
    if rows:
        sh.text((x0 + 4, y), "1. " + head + " — ลำดับและเบอร์ตรงกับรูปแปลนด้านล่าง", 3.0, "left", "text", True)
        y -= 3
        cols = [("ที่", 8, "center"), ("เบอร์", 14, "center"), ("ขนาด / ห้อง", 34, "center"), ("จำนวน", 13, "center"),
                ("ยาวรวม/พื้นที่", 22, "right"), ("คอนกรีต ลบ.ม.", 22, "right"),
                ("ไม้แบบ ตร.ม.", 20, "right"), ("เหล็ก กก.", 18, "right"),
                ("เหล็กเสริม", 70, "left"), ("ตำแหน่ง (กริด)", max(W - 221, 40), "left")]
        y = D.table(sh, x0 + 4, y, cols, rows, 1.9, 5.0, 6.0) - 6
    # 2. the BOQ lines of these works
    lines = boq_lines(title, cache)
    if lines:
        sh.text((x0 + 4, y), f"{'2' if rows else '1'}. รายการในบัญชีปริมาณงาน (BOQ) ของงานในแปลนนี้", 3.0, "left",
                "text", True)
        y -= 3
        cols = [("ลำดับ", 12, "center"), ("รายการ", 130, "left"), ("ปริมาณ", 24, "right"), ("หน่วย", 16, "center"),
                ("ที่มาของปริมาณ", max(W - 222, 40), "left"), ("ราคา", 40, "left")]
        body = []
        for i, ln in enumerate(lines, 1):
            miss = "ยังไม่มีราคา: " + ", ".join(ln.get("missing") or []) if ln.get("missing") else "มีราคาครบ"
            dsc = ln["desc"] + (" (รวมทั้งอาคาร)" if ln["group"] == "rebar" else "")
            body.append((str(i), dsc[:70], f"{ln['qty']:,.2f}", ln["unit"], str(ln.get("basis") or "")[:60],
                         miss))
        room = int(max((y - y0 - 20) / 5.0, 3))
        if len(body) > room:
            body = body[:room - 1] + [("…", f"และอีก {len(body) - room + 1} รายการ — ดูใน BOQ", "", "", "", "")]
        y = D.table(sh, x0 + 4, y, cols, body, 1.9, 5.0, 6.0) - 5
        tot = sum(ln["total"] for ln in lines)
        nmiss = sum(1 for ln in lines if ln.get("missing"))
        sh.text((x0 + 4, y), f"รวม {len(lines)} รายการ · เป็นเงิน {tot:,.2f} บาท (ตามราคาที่มีในโปรแกรม) · "
                             f"ยังไม่มีราคา {nmiss} รายการ", 2.6, "left", "text", True)
        y -= 6
    if kind:
        sh.text((x0 + 4, y), f"ตำแหน่งของทุกรายการในอาคาร: ดูแผ่นถัดไป «ตำแหน่งในอาคาร — {title}»", 2.4, "left",
                "text", True)
        y -= 6
    sh.text((x0 + 4, max(y, y0 + 8)), "หมายเหตุ: ปริมาณเหล็กรวมเผื่อ 5 % ตามหลักเกณฑ์ · หมวดงานตามหลักเกณฑ์ "
                                       "กรมบัญชีกลาง 2569 · " + ", ".join(Q.GROUP_TH.get(g, g) for g in gs), 2.0)


def plan_kind(title: str) -> str:
    return "floor" if title.startswith("แปลนพื้น") else "beam" if title.startswith("แปลนคาน") else \
        "footing" if title.startswith("แปลนฐานราก") else \
        "roof" if title.startswith(("แปลนหลังคา", "แปลนโครงหลังคา")) else ""


def where_page(sh, cache, title):
    """ตำแหน่งในอาคาร (owner, 2 Dec «ให้แสดงรูปด้วยว่าอยู่จุดไหนของอาคาร ผู้ควบคุมงานกับเจ้าของบ้านเข้าใจตรงกัน»):
    the key plan of the take-off page before it, the whole sheet, numbered and marked as its table."""
    from core import wanic_drawings as D
    x0, y0, x1, y1 = D.drawing_area()
    sh.scale = "-"
    sh.text((x0 + 4, y1 - 6), f"ตำแหน่งในอาคาร — {title}", 4.0, "left", "text", True)
    sh.text((x0 + 4, y1 - 12), "เลขในวงกลมและเบอร์ตรงกับตาราง «รายการวัสดุที่ถอดได้» แผ่นก่อนหน้า · "
                               "แนวกริด 1-2-3 / A-B-C ตรงกับแบบก่อสร้าง", 2.4)
    E = cache.E
    kind = plan_kind(title)
    key_plan(sh, E, (x0 + 4, y0 + 8, x1 - 4, y1 - 18), kind, floor=_floor_of(title) or 0,
             level=_level_of(title, E["n"]) if kind == "beam" else None)
