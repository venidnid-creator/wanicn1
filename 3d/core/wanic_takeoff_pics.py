# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รูปประกอบรายการวัสดุ (owner, 2 Dec: «ให้แสดงรูปภาพเพิ่มเติม ในแต่ละวัสดุ เพื่อความเข้าใจได้ง่ายขึ้นของผู้รับจ้าง
และผู้ว่าจ้าง เช่น เสา ฐานราก คาน แผ่นพื้น อื่นๆ ทุกรายการ»): for every mark of a plan's take-off page a picture
of its bars in three dimensions (an isometric sketch of the cage, as the model's «แสดงเหล็กเสริม») beside its
section drawn to scale with its sizes and bar marks (as the standard footing section).

The pictures are drawn from the same specs the calculation, the BOQ and the 3-D use — no GPU needed.
"""
from __future__ import annotations

import math

PER_PAGE = 6                 # cells on a sheet: 3 across, 2 down
COS30, SIN30 = math.cos(math.radians(30)), 0.5


# ---- the items of a plan ---------------------------------------------------------------------

def items_for(title, E, data) -> list:
    """[{"kind", "mark", "spec", "label"}] — what the take-off page of ``title`` lists, one picture each."""
    from core import wanic_building as B
    from core import wanic_free as FR
    from core import wanic_takeoff_pages as TP
    lib = E["lib"]
    out = []
    if title.startswith("แปลนฐานราก"):
        for mk in sorted({f["mark"] for f in E["footings"]}):
            sp = lib.get(mk, {})
            st = next((s_ for s_ in E["stumps"] for f in E["footings"] if f["mark"] == mk
                       and abs(s_["x"] - f["x"]) < 1e-6 and abs(s_["y"] - f["y"]) < 1e-6), None)
            out.append({"kind": "footing", "mark": mk, "spec": sp, "stump": lib.get(st["mark"], {}) if st else {},
                        "label": f"ฐานราก {mk}"})
            if int(float(sp.get("piles") or 0)):
                out.append({"kind": "pile", "mark": mk, "spec": sp, "label": f"เสาเข็ม (ฐาน {mk})"})
        for mk in sorted({s_["mark"] for s_ in E["stumps"]}):
            out.append({"kind": "column", "mark": mk, "spec": lib.get(mk, {}), "label": f"ตอม่อ {mk}", "H": 1.2})
        for mk in sorted({c["mark"] for c in E["columns"]}):
            out.append({"kind": "column", "mark": mk, "spec": lib.get(mk, {}), "label": f"เสา {mk}",
                        "H": float(E["H"])})
    elif title.startswith("แปลนคาน"):
        lvl = TP._level_of(title, E["n"])
        for mk in sorted({e["mark"] for e in E["beams"] if lvl is None or e["level"] == lvl}):
            out.append({"kind": "beam", "mark": mk, "spec": lib.get(mk, {}), "label": f"คาน {mk}"})
        H_ = E["H"]
        for bm in FR.free_of(data)["beams"]:
            z_ = float(bm["pts"][0][2])
            if lvl is not None and abs(z_ - lvl * H_) > 0.3 and abs(z_ - (lvl + 1) * H_) > 0.3:
                continue
            out.append({"kind": "cant" if bm.get("cant") else "beam", "mark": bm.get("mark") or "B1",
                        "spec": FR.spec_of(bm, lib, "B1"),
                        "label": f"{'คานยื่น' if bm.get('cant') else 'คานอิสระ'} {bm.get('mark') or 'B1'}",
                        "L": FR.length3(bm["pts"])})
    elif title.startswith("แปลนพื้น"):
        k = TP._floor_of(title) or 0
        for mk in sorted({s_["mark"] for s_ in E["slabs"] if s_["floor"] == k}):
            out.append({"kind": "slab", "mark": mk, "spec": lib.get(mk, {}), "label": f"พื้น {mk}"})
        for si, e in enumerate(E["stairs"]):
            if e["floor"] == k:
                out.append({"kind": "stair", "mark": f"ST.{si + 1}", "spec": e["st"], "index": si,
                            "label": f"บันได ST.{si + 1}"})
    elif title.startswith("แปลนโครงหลังคา"):           # (แปลนหลังคา: the same members — pictured once, here)
        s = B.settings_of(data)
        seen = set()
        for key, th in (("ridge", "อกไก่"), ("hip", "ตะเฆ่สัน"), ("rafter", "จันทัน"), ("purlin", "แป"),
                        ("post", "ดั้ง"), ("wallplate", "อะเส"), ("tiebeam", "ขื่อ"), ("strut", "ตุ๊กตา/ค้ำยัน")):
            sec = str(s.get(key) or "")
            if not sec or (key, sec) in seen:
                continue
            seen.add((key, sec))
            out.append({"kind": "steel", "mark": th, "spec": {"section": sec, "double": bool(s.get(f"dbl_{key}"))},
                        "label": f"{th} {sec}" + (" วางคู่" if s.get(f"dbl_{key}") else "")})
    return out


def all_items(title, cache) -> list:
    """The marks pictured from their specs, then every BOQ line of the plan's works (owner, 2 Dec «ทำต่อ»:
    the architecture and the systems too — wall, door, window, tiles, ceiling, roof tiles, gutter, pipe, lamp …)."""
    from core import wanic_takeoff_pages as TP
    out = items_for(title, cache.E, cache.data)
    seen = set()
    for ln in TP.boq_lines(title, cache):
        key = ln["desc"]
        if key in seen:
            continue
        seen.add(key)
        out.append({"kind": "boq", "mark": "", "spec": {}, "line": ln, "label": ln["desc"]})
    return out


def pages_for(title, cache) -> int:
    n = len(all_items(title, cache))
    return (n + PER_PAGE - 1) // PER_PAGE


# ---- drawing ---------------------------------------------------------------------------------

def _iso(p):
    x, y, z = p
    return ((x - y) * COS30, (x + y) * SIN30 + z)


def _fit(sh, segs, box, color_layers=True):
    """Draw 3-D segments [(a, b, layer, w)] isometrically, fitted in ``box``."""
    if not segs:
        return
    pts = [_iso(q) for a, b, _l, _w in segs for q in (a, b)]
    u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts)
    v0, v1 = min(p[1] for p in pts), max(p[1] for p in pts)
    bx0, by0, bx1, by1 = box
    k = min((bx1 - bx0 - 4) / max(u1 - u0, 1e-6), (by1 - by0 - 4) / max(v1 - v0, 1e-6))
    ox = bx0 + 2 + ((bx1 - bx0 - 4) - (u1 - u0) * k) / 2
    oy = by0 + 2 + ((by1 - by0 - 4) - (v1 - v0) * k) / 2
    for a, b, layer, w in segs:
        pa, pb = _iso(a), _iso(b)
        sh.line((ox + (pa[0] - u0) * k, oy + (pa[1] - v0) * k), (ox + (pb[0] - u0) * k, oy + (pb[1] - v0) * k),
                layer, w)


def _box_edges(x0, y0, z0, x1, y1, z1):
    c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
         (x0, y1, z1)]
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    return [(c[i], c[j], "grid", 0.13) for i, j in e]


def _stirrup(cx, cy0, cy1, z0, z1, x, d_mm, along_y=False):
    """A closed stirrup with its 135° hooks: [(a, b, layer, w)]."""
    w = max(d_mm / 1000.0 * 1.5, 0.006) * 30
    if along_y:
        pts = [(cx, cy0, z0), (cx, cy1, z0), (cx, cy1, z1), (cx, cy0, z1)]
    else:
        pts = [(cy0, x, z0), (cy1, x, z0), (cy1, x, z1), (cy0, x, z1)]
    out = [(pts[i], pts[(i + 1) % 4], "rebar", 0.3) for i in range(4)]
    c = pts[3]
    tail = 0.06
    d1 = [(pts[0][i] - c[i]) for i in range(3)]
    d2 = [(pts[2][i] - c[i]) for i in range(3)]
    n1 = math.sqrt(sum(v * v for v in d1)) or 1
    n2 = math.sqrt(sum(v * v for v in d2)) or 1
    dg = [d1[i] / n1 + d2[i] / n2 for i in range(3)]
    nd = math.sqrt(sum(v * v for v in dg)) or 1
    out.append((c, tuple(c[i] + dg[i] / nd * tail for i in range(3)), "rebar", 0.3))
    return out


def cage(item, E, data) -> list:
    """The 3-D segments of an item's bars (and its concrete outline, thin)."""
    from core import wanic_rc as R
    from core import wanic_stair as ST
    sp, kind = item["spec"], item["kind"]
    segs = []
    if kind == "footing":
        w, l_, t = float(sp.get("w", 1.0)), float(sp.get("l", sp.get("w", 1.0))), float(sp.get("t", 0.3))
        segs += _box_edges(-w / 2, -l_ / 2, 0, w / 2, l_ / 2, t)
        bar = R.parse_bar(sp.get("bars") or "DB12@0.15")
        c = 0.075
        if bar and bar.s:
            for i in range(R.mesh_count(l_, bar.s, c)):
                y = -l_ / 2 + c + (l_ - 2 * c) * i / max(R.mesh_count(l_, bar.s, c) - 1, 1)
                segs.append(((-w / 2 + c, y, c), (w / 2 - c, y, c), "rebar", 0.35))
            for i in range(R.mesh_count(w, bar.s, c)):
                x = -w / 2 + c + (w - 2 * c) * i / max(R.mesh_count(w, bar.s, c) - 1, 1)
                segs.append(((x, -l_ / 2 + c, c + 0.015), (x, l_ / 2 - c, c + 0.015), "rebar", 0.35))
        st = item.get("stump") or {}
        b = float(st.get("b", 0.2))
        mb = R.parse_bar(st.get("main") or "4-DB12") or R.parse_bar("4-DB12")
        leg = R.foot_leg(mb, w / 2 - b / 2 - 0.075)
        for px, py in R.column_bar_points(b, b, 0.035, mb.n):
            ln = math.hypot(px, py) or 1
            segs.append(((px, py, c + 0.03), (px, py, t + 0.9), "rebar", 0.45))
            segs.append(((px, py, c + 0.03), (px + px / ln * leg, py + py / ln * leg, c + 0.03), "rebar", 0.45))
        segs += _box_edges(-b / 2, -b / 2, t, b / 2, b / 2, t + 0.9)
        tie = R.parse_bar(st.get("tie") or "RB6@0.15")
        z = t + 0.05
        while z < t + 0.88:
            hb = b / 2 - 0.035
            segs += [((-hb, -hb, z), (hb, -hb, z), "rebar", 0.25), ((hb, -hb, z), (hb, hb, z), "rebar", 0.25),
                     ((hb, hb, z), (-hb, hb, z), "rebar", 0.25), ((-hb, hb, z), (-hb, -hb, z), "rebar", 0.25)]
            z += (tie.s if tie and tie.s else 0.15)
    elif kind == "pile":
        pb = float(sp.get("pile_b") or 0.18)
        segs += _box_edges(-pb / 2, -pb / 2, 0, pb / 2, pb / 2, 1.6)
        for sx in (-1, 1):
            for sy in (-1, 1):
                segs.append(((sx * pb / 4, sy * pb / 4, 0.0), (sx * pb / 4, sy * pb / 4, 1.6), "rebar", 0.4))
        segs.append(((-pb, 0, 1.6), (pb, 0, 1.6), "dim", 0.13))
    elif kind == "column":
        b = float(sp.get("b", 0.2))
        h = float(sp.get("h", b))
        H = min(float(item.get("H") or 3.0), 1.8)
        segs += _box_edges(-b / 2, -h / 2, 0, b / 2, h / 2, H)
        cv = R.cover_of(sp, "column")
        main = R.parse_bar(sp.get("main") or "4-DB12") or R.parse_bar("4-DB12")
        for px, py in R.column_bar_points(b, h, cv, main.n):
            segs.append(((px, py, 0.0), (px, py, H), "rebar", 0.45))
        tie = R.parse_bar(sp.get("tie") or "RB6@0.15")
        z, k_ = 0.05, 0
        cx, cy = b / 2 - cv, h / 2 - cv
        while z < H - 0.03:
            ring = [(-cx, -cy, z), (cx, -cy, z), (cx, cy, z), (-cx, cy, z)]
            segs += [(ring[i], ring[(i + 1) % 4], "rebar", 0.25) for i in range(4)]
            c = ring[k_ % 4]
            segs.append((c, (c[0] * 0.6, c[1] * 0.6, z), "rebar", 0.25))           # the 135° hook, inwards
            z += (tie.s if tie and tie.s else 0.15)
            k_ += 1
        for (ax, ay), (bx, by) in R.column_cross_ties(b, h, cv, main):
            segs.append(((ax, ay, H / 2), (bx, by, H / 2), "rebar", 0.25))
    elif kind in ("beam", "cant"):
        b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
        L = min(float(item.get("L") or 2.0), 2.0)
        segs += _box_edges(0, -b / 2, -h, L, b / 2, 0)
        cv = R.cover_of(sp, "beam") + 0.006
        for key, z, top in (("top", -cv, True), ("bot", -h + cv, False)):
            bar = R.parse_bar(sp.get(key))
            if not bar or not bar.n:
                continue
            leg = R.beam_end_leg(bar, h, top) * (-1 if top else 1)
            for i in range(bar.n):
                y = -b / 2 + cv + (b - 2 * cv) * (i / (bar.n - 1) if bar.n > 1 else 0.5)
                x0 = -R.lap_length(bar) * 0.5 if (kind == "cant" and top) else 0.0
                segs.append(((x0, y, z), (L, y, z), "rebar", 0.45))
                if kind == "cant":
                    segs.append(((L, y, z), (L, y, z + leg), "rebar", 0.45))
        st = R.parse_bar(sp.get("stir") or "RB6@0.15")
        x = 0.05
        while x < L - 0.03:
            segs += _stirrup(x, -b / 2 + cv, b / 2 - cv, -h + cv, -cv, x, st.d if st else 6, along_y=True)
            x += (st.s if st and st.s else 0.15)
    elif kind == "slab":
        t = float(sp.get("t", 0.10))
        a = 2.0
        segs += _box_edges(0, 0, 0, a, a, t)
        bar = R.parse_bar(sp.get("bars") or "RB9@0.20")
        s_ = bar.s if bar and bar.s else 0.2
        c = 0.025
        n = int(a / s_) + 1
        for i in range(n):
            v = c + (a - 2 * c) * i / max(n - 1, 1)
            segs.append(((c, v, c), (a - c, v, c), "rebar", 0.35))
            segs.append(((v, c, c + 0.01), (v, a - c, c + 0.01), "rebar", 0.35))
            if v < a / 4:                                       # the top bars over the beam (Ln/4)
                segs.append(((c, v, t - c), (a / 4, v, t - c), "rebar", 0.35))
    elif kind == "stair":
        for pc in ST.bar_pieces(data):
            if pc.get("stair") != item.get("index"):
                continue
            for path in pc["paths"][::2]:
                segs += [(p, q, "rebar", 0.3) for p, q in zip(path, path[1:])]
    elif kind == "boq":
        from core import wanic_takeoff_sketch as SK
        segs = SK.sketch_for(item["label"])
    elif kind == "steel":
        # a C channel a metre long, two back to back when laid double
        nm = str(sp.get("section") or "")
        dims = [float(v) for v in nm.replace("C", "").replace("×", " ").split()[:3] if _num(v)]
        H_, B_, D_ = (dims + [150, 65, 20])[:3]
        H_, B_, D_ = H_ / 1000, B_ / 1000, D_ / 1000
        prof = [(B_, D_), (B_, 0), (0, 0), (0, H_), (B_, H_), (B_, H_ - D_)]
        for sgn in ((1, -1) if sp.get("double") else (1,)):
            for (y0, z0), (y1, z1) in zip(prof, prof[1:]):
                for x in (0.0, 1.0):
                    segs.append(((x, sgn * y0, z0), (x, sgn * y1, z1), "struct", 0.35))
                segs.append(((0.0, sgn * y0, z0), (1.0, sgn * y0, z0), "struct", 0.25))
    return segs


def _num(v):
    try:
        float(v)
        return True
    except ValueError:
        return False


def section(sh, item, box):
    """The item's section to scale with its sizes and bar marks."""
    from core import wanic_rc as R
    sp, kind = item["spec"], item["kind"]
    bx0, by0, bx1, by1 = box
    W, H = bx1 - bx0, by1 - by0
    if kind == "boq":
        ln = item["line"]
        miss = ("ยังไม่มีราคา: " + ", ".join(ln.get("missing") or [])) if ln.get("missing") else "มีราคาครบ"
        txt = [f"ปริมาณ {ln['qty']:,.2f} {ln['unit']}", str(ln.get("basis") or "")[:58],
               str(ln.get("basis") or "")[58:116], miss]
        for i, t_ in enumerate(t for t in txt if t):
            sh.text((bx0 + 3, by1 - 4 - i * 3.8), t_, 2.0, "left", "text", i == 0)
        return
    if kind in ("beam", "cant", "column"):
        b = float(sp.get("b", 0.2))
        h = float(sp.get("h", 0.4 if kind != "column" else b))
        k = min((W - 22) / b, (H - 12) / h)
        x, y = bx0 + 6, by0 + 6
        sh.rect(x, y, x + b * k, y + h * k, "struct", 0.4)
        cv = (R.cover_of(sp, "column" if kind == "column" else "beam")) * k
        sh.rect(x + cv * 0.7, y + cv * 0.7, x + b * k - cv * 0.7, y + h * k - cv * 0.7, "rebar", 0.2)
        if kind == "column":
            main = R.parse_bar(sp.get("main") or "4-DB12") or R.parse_bar("4-DB12")
            for px, py in R.column_bar_points(b, h, R.cover_of(sp, "column"), main.n):
                sh.circle((x + (px + b / 2) * k, y + (py + h / 2) * k), 0.7, "rebar", 0.4)
            txt = [f"{b:g}×{h:g} ม.", f"{sp.get('main', '-')}", f"ปลอก {sp.get('tie', '-')} งอ 135°"]
        else:
            for key, yy in (("top", y + h * k - cv), ("bot", y + cv)):
                bar = R.parse_bar(sp.get(key))
                n = bar.n if bar and bar.n else 2
                for i in range(n):
                    bx = x + cv + (b * k - 2 * cv) * (i / (n - 1) if n > 1 else 0.5)
                    sh.circle((bx, yy), 0.7, "rebar", 0.4)
            txt = [f"{b:g}×{h:g} ม.", f"บน {sp.get('top', '-')}", f"ล่าง {sp.get('bot', '-')}",
                   f"ปลอก {sp.get('stir', '-')} งอ 135°"]
        for i, t_ in enumerate(txt):
            sh.text((x + b * k + 3, y + h * k - 2.5 - i * 3.6), t_, 2.0)
    elif kind == "footing":
        w, t = float(sp.get("w", 1.0)), float(sp.get("t", 0.3))
        st = item.get("stump") or {}
        b = float(st.get("b", 0.2))
        k = min((W - 26) / w, (H - 14) / (t + 0.6))
        x, y = bx0 + 6, by0 + 8
        sh.rect(x, y, x + w * k, y + t * k, "struct", 0.4)
        sh.rect(x - 1, y - 3, x + w * k + 1, y, "hatch", 0.2)                 # lean concrete
        cx = x + w * k / 2
        sh.poly([(cx - b * k / 2, y + t * k), (cx - b * k / 2, y + (t + 0.6) * k)], "struct", 0.4, closed=False)
        sh.poly([(cx + b * k / 2, y + t * k), (cx + b * k / 2, y + (t + 0.6) * k)], "struct", 0.4, closed=False)
        c = 0.075 * k
        sh.line((x + c, y + c), (x + w * k - c, y + c), "rebar", 0.4)
        for i in range(7):
            sh.circle((x + c + (w * k - 2 * c) * i / 6, y + c + 0.9), 0.5, "rebar", 0.3)
        for sx in (-1, 1):
            xx = cx + sx * (b * k / 2 - 0.035 * k)
            sh.poly([(xx, y + (t + 0.6) * k), (xx, y + c + 1.3), (xx + sx * 0.3 * k, y + c + 1.3)], "rebar", 0.45,
                    closed=False)
        sh.text((x + w * k + 2, y + t * k - 2), f"{w:g}×{float(sp.get('l', w)):g}×{t:g} ม.", 2.0)
        sh.text((x + w * k + 2, y + t * k - 5.6), f"ตะแกรง {sp.get('bars', '-')}", 2.0)
        sh.text((x + w * k + 2, y + t * k - 9.2), f"ตอม่อ {st.get('main', '-')}", 2.0)
        sh.text((x + w * k + 2, y - 2.6), "คอนกรีตหยาบ 5 ซม. · ทราย 5 ซม.", 1.8)
    elif kind == "slab":
        t = float(sp.get("t", 0.10))
        k = (W - 10) / 1.2
        x, y = bx0 + 5, by0 + H / 2
        sh.rect(x, y, x + 1.2 * k, y + t * k, "struct", 0.4)
        c = 0.025 * k
        sh.line((x, y + c), (x + 1.2 * k, y + c), "rebar", 0.4)
        sh.line((x, y + t * k - c), (x + 0.4 * k, y + t * k - c), "rebar", 0.4)
        for i in range(7):
            sh.circle((x + 0.1 * k + i * 0.17 * k, y + c + 0.9), 0.5, "rebar", 0.3)
        sh.text((x, y - 4), f"หนา {t:g} ม. · ตะแกรง {sp.get('bars', '-')}", 2.0)
        sh.text((x, y - 7.6), "เหล็กบนเหนือคาน Ln/3 (ต่อเนื่อง) · Ln/4 (ริมนอก)", 1.8)
    elif kind == "pile":
        pb = float(sp.get("pile_b") or 0.18)
        k = min((W - 30) / pb, (H - 10) / pb) * 0.6
        x, y = bx0 + 8, by0 + 6
        sh.rect(x, y, x + pb * k, y + pb * k, "struct", 0.4)
        for sx in (0.25, 0.75):
            for sy in (0.25, 0.75):
                sh.circle((x + sx * pb * k, y + sy * pb * k), 0.6, "rebar", 0.4)
        sh.text((x + pb * k + 3, y + pb * k - 2), f"{sp.get('pile_name') or f'{pb:g}×{pb:g} ม.'}", 2.0)
        sh.text((x + pb * k + 3, y + pb * k - 5.6), f"ยาว {float(sp.get('pile_len', 6)):g} ม. · "
                                                     f"{int(float(sp.get('piles') or 0))} ต้น/ฐาน", 2.0)
    elif kind == "stair":
        from core import wanic_stair as ST
        from core import wanic_building as B
        p = ST.params(B.settings_of(item.get("data") or {}))
        sh.text((bx0 + 4, by1 - 6), f"เหล็กหลัก {sp.get('bars') or p['stair_bars']}", 2.0)
        sh.text((bx0 + 4, by1 - 9.6), f"เหล็กกันร้าว {sp.get('temp') or p['stair_temp']}", 2.0)
        sh.text((bx0 + 4, by1 - 13.2), "เหล็กบนเหนือที่รองรับ Ln/4 · ปลายฝัง 0.30 ม.", 1.8)
        sh.text((bx0 + 4, by1 - 16.8), "ชานพัก: ตะแกรงสองทาง", 1.8)
    elif kind == "steel":
        nm = str(sp.get("section") or "")
        dims = [float(v) for v in nm.replace("C", "").replace("×", " ").split() if _num(v)]
        Hm, Bm, Dm, tm = (dims + [150, 65, 20, 3.2])[:4]
        k = min((H - 10) / Hm, 0.45)
        x, y = bx0 + W * 0.62, by0 + 8
        for sgn in ((1, -1) if sp.get("double") else (1,)):
            ox = x + (Bm * k if sgn < 0 else 0)
            pr = [(Bm, Dm), (Bm, 0), (0, 0), (0, Hm), (Bm, Hm), (Bm, Hm - Dm)]
            sh.poly([(ox + sgn * px * k if sgn > 0 else ox + Bm * k - px * k + Bm * k, y + py * k) for px, py in pr],
                    "struct", 0.45, closed=False)
        sh.text((x - 2, y + Hm * k / 2), f"H {Hm:g}", 1.8, "right", "dim")
        sh.text((x + Bm * k / 2, y + Hm * k + 1.2), f"B {Bm:g}", 1.8, "center", "dim")
        sh.text((x, y - 4.0), f"lip {Dm:g} · หนา t {tm:g} มม.", 1.8, "left", "dim")
        sh.text((bx0 + 4, by1 - 6), str(sp.get("section")), 2.2, "left", "text", True)
        sh.text((bx0 + 4, by1 - 9.6), "วางคู่ (2 ตัวประกบหลังชน)" if sp.get("double") else "วางเดี่ยว", 2.0)
        sh.text((bx0 + 4, by1 - 13.2), "ทาสีกันสนิม 2 รอบ · เชื่อมรอบรอยต่อ", 1.8)


def page(sh, cache, title, part=0):
    """รูปประกอบรายการ: up to six items, each its 3-D cage and its section."""
    from core import wanic_drawings as D
    E = cache.E
    data = cache.data
    items = all_items(title, cache)[part * PER_PAGE:(part + 1) * PER_PAGE]
    x0, y0, x1, y1 = D.drawing_area()
    sh.scale = "-"
    sh.text((x0 + 4, y1 - 6), f"รูปประกอบรายการ — {title}" + (f" ({part + 1})" if part else ""), 4.0, "left",
            "text", True)
    sh.text((x0 + 4, y1 - 12), "ภาพเหล็กเสริม 3 มิติ (บน) และรูปตัดพร้อมขนาด (ล่าง) ของทุกรายการในตาราง "
                               "«รายการวัสดุที่ถอดได้» — ให้ผู้รับจ้างและผู้ว่าจ้างเข้าใจตรงกัน", 2.4)
    cols, rows = 3, 2
    cw = (x1 - x0 - 8) / cols
    ch = (y1 - 18 - y0 - 4) / rows
    for i, it in enumerate(items):
        it = dict(it, data=data)
        c, r = i % cols, i // cols
        bx0 = x0 + 4 + c * cw
        by1 = y1 - 18 - r * ch
        bx1, by0 = bx0 + cw - 3, by1 - ch + 3
        sh.rect(bx0, by0, bx1, by1, "frame", 0.25)
        lab = f"{part * PER_PAGE + i + 1}. {it['label']}"
        cut = 52
        sh.text((bx0 + 3, by1 - 5), lab[:cut], 2.8 if len(lab) <= cut else 2.4, "left", "text", True)
        top = by1 - 8
        if len(lab) > cut:
            sh.text((bx0 + 3, by1 - 8.6), lab[cut:cut * 2], 2.4, "left", "text", True)
            top = by1 - 11
        _fit(sh, cage(it, E, data), (bx0 + 3, by0 + (by1 - by0) * 0.42, bx1 - 3, top))
        section(sh, it, (bx0 + 3, by0 + 2, bx1 - 3, by0 + (by1 - by0) * 0.42 - 2))
