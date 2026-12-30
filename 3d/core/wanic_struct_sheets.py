# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบบโครงสร้างจากผลออกแบบ (S sheets drawn from the designed members):

- รายละเอียดคาน — every continuous beam line in elevation: the supports on
  their grid bubbles, the spans, the top bars (the corner bars run through,
  the extra bars over each support reach L/4 into the spans either side),
  the bottom bars (the corner bars run through, the extra bars stop L/5
  from the supports), the stirrups, the level, then the section at the
  start, the middle and the end of each span;
- รายละเอียดฐานราก — every footing mark in plan and in section;
- รายละเอียดเสา — the section of every column mark, storey range by storey
  range (stump → floor 1, floor 1 → floor 2, …);
- รายละเอียดพื้น — every slab mark in a continuous section (top bars L/4
  over the supports, bottom bars through) or on the ground (sand bed).

The bars come from the members' library marks — the same ones the
calculation booklet checks. Paper units are mm (origin lower left)."""
from __future__ import annotations

import math

from core import wanic_drawings as D


def _sp(s):
    """A spacing as the calc book writes it (wanic_rc.spacing)."""
    from core import wanic_rc
    return wanic_rc.spacing(s)

SECTION_K = 1000.0 / 25          # the sections at 1:25


def _count(text) -> tuple:
    """("3-DB16") → (3, "DB16")."""
    n, name, _d, _s = D._bars(text)
    return n, name


# ---- beam lines -----------------------------------------------------------------------

def beam_lines(E) -> list:
    """Continuous beam lines: [{"level", "dir", "at", "spans": [(s0, s1, mark)], "z"}]
    with s along the line (m), grouped by level, direction and grid line."""
    groups = {}
    for bm in E["beams"]:
        (x0, y0), (x1, y1) = bm["p0"], bm["p1"]
        if abs(y1 - y0) < 1e-6:
            key = (bm["level"], "x", round(y0, 3))
            a, b = sorted((x0, x1))
        elif abs(x1 - x0) < 1e-6:
            key = (bm["level"], "y", round(x0, 3))
            a, b = sorted((y0, y1))
        else:
            continue
        groups.setdefault(key, []).append((a, b, bm["mark"], float(bm.get("z", 0.0))))
    out = []
    for (lvl, d, at), segs in sorted(groups.items()):
        segs.sort()
        run = [segs[0]]
        for s in segs[1:]:
            if abs(s[0] - run[-1][1]) < 1e-6:
                run.append(s)
            else:
                out.append({"level": lvl, "dir": d, "at": at, "spans": run, "z": run[0][3]})
                run = [s]
        out.append({"level": lvl, "dir": d, "at": at, "spans": run, "z": run[0][3]})
    # columns on the drawing's grid (settings.column_grid): one span across a joint with no column that this
    # line carries (as the calc book's continuous beam); each support says what holds it — a column, or the
    # beam this one rests on (คานซอย)
    carry = {(int(lv), round(p[0], 3), round(p[1], 3)): (ax, round(c, 3))
             for (lv, p), (ax, c) in (E.get("carry") or {}).items()}
    cols = {(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"]} | \
        {(round(c["x"], 3), round(c["y"], 3)) for c in E.get("stumps") or []}
    for ln in out:
        def pt(v, ln=ln):
            return (round(v, 3), round(ln["at"], 3)) if ln["dir"] == "x" else (round(ln["at"], 3), round(v, 3))
        if carry:
            merged = [ln["spans"][0]]
            for sp in ln["spans"][1:]:
                a0, b0, m0, z0 = merged[-1]
                p = pt(b0)
                if sp[2] == m0 and p not in cols and carry.get((int(ln["level"]),) + p) == (ln["dir"], round(ln["at"], 3)):
                    merged[-1] = (a0, sp[1], m0, z0)
                else:
                    merged.append(sp)
            ln["spans"] = merged
        pts = [ln["spans"][0][0]] + [s_[1] for s_ in ln["spans"]]
        ln["supports"] = ["col" if (not carry or pt(v) in cols) else "beam" for v in pts]
    return out


def line_name(E, ln) -> str:
    xs, ys = D.grids(E)
    if ln["dir"] == "x":
        j = min(range(len(ys)), key=lambda i: abs(ys[i] - ln["at"])) if ys else 0
        return f"แนวแกน {D.axis_name(j)}"
    i = min(range(len(xs)), key=lambda i: abs(xs[i] - ln["at"])) if xs else 0
    return f"แนวแกน {i + 1}"


def level_name(E, lvl) -> str:
    return "คานคอดิน" if lvl == 0 else "คานหลังคา" if lvl == E["n"] else f"คานชั้น {lvl + 1}"


def _support_names(E, ln) -> list:
    xs, ys = D.grids(E)
    pts = [ln["spans"][0][0]] + [s[1] for s in ln["spans"]]
    names = []
    for p in pts:
        if ln["dir"] == "x":
            i = min(range(len(xs)), key=lambda i: abs(xs[i] - p)) if xs else 0
            names.append(str(i + 1) if xs and abs(xs[i] - p) < 1e-3 else "")
        else:
            j = min(range(len(ys)), key=lambda j: abs(ys[j] - p)) if ys else 0
            names.append(D.axis_name(j) if ys and abs(ys[j] - p) < 1e-3 else "")
    return names


def section_bars(sh, x, y, b, h, top_n, bot_n, k=SECTION_K, cov=0.035):
    """A beam / column-face section: outline, stirrup, top and bottom bars."""
    w, hh = b * k, h * k
    sh.rect(x, y, x + w, y + hh, "struct", 0.35)
    c = cov * k
    sh.rect(x + c * 0.7, y + c * 0.7, x + w - c * 0.7, y + hh - c * 0.7, "rebar", 0.18)
    D.stirrup_hooks(sh, x + w - c * 0.7, y + hh - c * 0.7, k, "rebar", 0.18)
    for n, yy in ((max(int(top_n), 2), y + hh - c), (max(int(bot_n), 2), y + c)):
        n = max(int(n), 0)
        for i in range(n):
            bx = x + c + (w - 2 * c) * (i / (n - 1) if n > 1 else 0.5)
            sh.circle((bx, yy), 0.55, "rebar", 0.35)


def beam_profile(sh, E, ln, x0, ytop, width, k_max=1000.0 / 30) -> float:
    """One beam line from ``ytop`` down; returns the y below it."""
    lib = E["lib"]
    spans = ln["spans"]
    s0 = spans[0][0]
    total = spans[-1][1] - s0
    k = min(k_max, (width - 20) / max(total, 0.5))
    x = x0 + 10
    names = _support_names(E, ln)
    hmax = max(float(lib.get(m, {}).get("h", 0.4)) for _a, _b, m, _z in spans)
    # heading: the line, its level
    sh.text((x0, ytop), f"{level_name(E, ln['level'])} {line_name(E, ln)}", 3.0, "left", "text", True)
    sh.text((x0 + width, ytop), f"ระดับ {ln['z']:+.2f}", 2.4, "right", "struct")
    yb = ytop - 20 - hmax * k                         # beam soffit
    ytopbeam = yb + hmax * k
    # supports: grid bubbles, column stubs, span dimensions
    pts = [spans[0][0]] + [s[1] for s in spans]
    for i, p in enumerate(pts):
        px = x + (p - s0) * k
        sh.line((px, ytopbeam + 13), (px, yb - 6), "grid", 0.13, True)
        if names[i]:
            sh.circle((px, ytopbeam + 15.5), 2.6, "grid", 0.25)
            sh.text((px, ytopbeam + 14.6), names[i], 2.2, "center", "grid")
        cb = 0.2 * k
        if (ln.get("supports") or ["col"] * len(pts))[i] == "beam":
            # on the beam that carries it (คานซอย): that beam's section, dashed, no column under it
            sh.rect(px - cb / 2, yb - 0.5, px + cb / 2, ytopbeam, "struct", 0.25, True)
            sh.text((px, yb - 9.0), "วางบนคาน", 1.5, "center", "struct")
            continue
        sh.rect(px - cb / 2, yb - 5, px + cb / 2, yb, "struct", 0.3)
        sh.rect(px - cb / 2, ytopbeam, px + cb / 2, ytopbeam + 4, "struct", 0.3, True)
    for (a, b_, m, _z) in spans:
        pa, pb = x + (a - s0) * k, x + (b_ - s0) * k
        n0 = len(sh.items)
        sh.line((pa, ytopbeam + 9), (pb, ytopbeam + 9), "dim", 0.13)
        for t in (pa, pb):
            sh.line((t - 0.7, ytopbeam + 8.3), (t + 0.7, ytopbeam + 9.7), "dim", 0.25)
        sh.text(((pa + pb) / 2, ytopbeam + 9.7), D.mm(b_ - a), 2.0, "center", "dim")
        D.record_dim(sh, n0, (pa, ytopbeam + 9), (pb, ytopbeam + 9), ((pa + pb) / 2, ytopbeam + 9.7), D.mm(b_ - a))
        sh.rect((pa + pb) / 2 - 5, ytopbeam + 3, (pa + pb) / 2 + 5, ytopbeam + 7, "struct", 0.25)
        sh.text(((pa + pb) / 2, ytopbeam + 3.9), m, 2.2, "center", "struct", True)
    # the beam and its bars
    sh.poly([(x, yb), (x + total * k, yb), (x + total * k, ytopbeam), (x, ytopbeam)], "struct", 0.4)
    cv = 1.2
    ytb, ybb = ytopbeam - cv, yb + cv
    sh.line((x - 1.5, ytb), (x + total * k + 1.5, ytb), "rebar", 0.45)          # top corner bars, through
    sh.line((x - 1.5, ybb), (x + total * k + 1.5, ybb), "rebar", 0.45)          # bottom corner bars, through
    # the outer ends (owner, 1 Dec «เหล็กเสริมในปลายคานต้องลงมาอีก»): the top bars turn down to the
    # bottom bars, the bottom bars up 12 d — R.beam_end_leg, as the 3-D and the cutting list
    from core import wanic_rc as R
    ends_txt = []
    for xe, (a_, b__, m_, _z_), sg in ((x - 1.5, spans[0], 1), (x + total * k + 1.5, spans[-1], -1)):
        sp_ = lib.get(m_, {})
        hh_ = float(sp_.get("h", 0.4))
        tb_ = R.parse_bar(sp_.get("top") or "2-DB12") or R.parse_bar("2-DB12")
        bb_ = R.parse_bar(sp_.get("bot") or "2-DB12") or R.parse_bar("2-DB12")
        lt, lb = R.beam_end_leg(tb_, hh_), R.beam_end_leg(bb_, hh_, top=False)
        sh.line((xe, ytb), (xe, max(ytb - lt * k, ybb + 0.4)), "rebar", 0.45)
        sh.line((xe + sg * 0.9, ybb), (xe + sg * 0.9, min(ybb + lb * k, ytb - 0.4)), "rebar", 0.45)
        ends_txt.append((lt, lb))
    lt, lb = max(e_[0] for e_ in ends_txt), max(e_[1] for e_ in ends_txt)
    sh.text((x0 + 75, ytop), f"ปลายคานริม: เหล็กบนงอลง {lt:.2f} ม. · เหล็กล่างงอขึ้น {lb:.2f} ม. (มยผ. 1103-52)",
            2.0, "left", "rebar")
    # the owner (25 พ.ย. 69): the drawing follows the calc book — it takes every top and
    # bottom bar of the beam's settings at L, M and R, so every bar runs the whole span
    for (a, b_, m, _z) in spans:
        spec = lib.get(m, {})
        nb, bname = _count(spec.get("bot"))
        nt, tname = _count(spec.get("top"))
        pa, pb = x + (a - s0) * k, x + (b_ - s0) * k
        L = b_ - a
        if nb > 2:                                                                # the inner bottom bars, through
            sh.line((pa + 0.05 * k, ybb + 1.0), (pb - 0.05 * k, ybb + 1.0), "rebar", 0.45)
        if nt > 2:                                                                # the inner top bars, through
            sh.line((pa + 0.05 * k, ytb - 1.0), (pb - 0.05 * k, ytb - 1.0), "rebar", 0.45)
        bt_ = f"{nb}-{bname} ตลอดแนว"
        sh.text(((pa + pb) / 2, yb - 3.2), bt_ if 0.62 * 1.8 * len(bt_) <= (pb - pa) - 2.0 else f"{nb}-{bname}", 1.8,
                "center", "rebar")
        # the top bars' note between the middle cut and the end cut — at a fixed 12 mm it ran over the cut's
        # number in a short span (review 23 Dec, S-13–S-16); shortened, then smaller, to the room there
        room = 0.38 * (pb - pa) - 4.0
        tt, th = f"{nt}-{tname} ตลอดแนว", 1.6
        if 0.74 * th * len(tt) > room:
            tt = f"{nt}-{tname}"
        if 0.74 * th * len(tt) > room:
            th = max(1.0, room / (0.74 * len(tt)))
        sh.text(((pa + pb) / 2 + 2.6, ytopbeam + 1.0), tt, th, "left", "rebar")
        _n, sname, _d, ss = D._bars(spec.get("stir"))
        if ss:
            from core import wanic_rc as R
            zone, es = R.end_stirrups(spec)
            zone = min(zone, L / 3)
            t = pa + 0.05 * k
            last = -9.0
            while t < pb - 0.05 * k:
                if t - last >= 1.2:                                               # no closer than 1.2 mm on paper
                    sh.line((t, ybb + 0.3), (t, ytb - 0.3), "rebar", 0.13)
                    last = t
                near = (t - pa) < zone * k or (pb - t) < zone * k
                t += (es if near else ss) * k
            st_ = f"ป.{sname} ปลายคาน 2h @{R.spacing(es)} · กลางช่วง @{R.spacing(ss)}"
            if 0.62 * 1.6 * len(st_) > (pb - pa) - 2.0:                          # a short span: the short form
                st_ = f"ป.{sname} @{R.spacing(es)}/{R.spacing(ss)}"
            sh.text(((pa + pb) / 2, yb - 6.0), st_, 1.6, "center", "rebar")
    # sections at the start, the middle and the end of each span
    # (owner 14 Dec, the ground-beam sheet circled — as the DPT standard set): each section is cut on the
    # elevation (a numbered cut mark through the beam) and named under it «ตัด n-n», with its stirrups
    ys = yb - 13
    sec_h = 0
    no = 0
    from core import wanic_rc as R
    for (a, b_, m, _z) in spans:
        spec = lib.get(m, {})
        b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        nt, tname = _count(spec.get("top"))
        nb, bname = _count(spec.get("bot"))
        _n, sname, _d, ss = D._bars(spec.get("stir"))
        es = R.end_stirrups(spec)[1] if ss else 0.0
        pa, pb = x + (a - s0) * k, x + (b_ - s0) * k
        # every section at the caption's 1:25 (owner 30 Dec, S-13: a 1.20 m span drew its three cuts smaller than the
        # others of the same 35×45): a span too short for three takes one cut at mid-span, the same size
        room = (pb - pa) / max(b + 0.25, 0.3)
        cuts = ((0.12, nt, nb), (0.5, nt, nb), (0.88, nt, nb))
        if room / 3 < SECTION_K:
            cuts = ((0.5, nt, nb),)
        sk = min(SECTION_K, room / len(cuts))
        for frac, tn, bn in cuts:                                                  # as the calc book's L, M, R
            no += 1
            cx = pa + (pb - pa) * frac
            for y_a, y_b in ((ytopbeam + 0.6, ytopbeam + 2.6), (yb - 0.3, yb - 1.2)):   # the cut mark
                sh.line((cx, y_a), (cx, y_b), "cut", 0.5)
            sh.text((cx + 0.7, ytopbeam + 0.9), str(no), 1.6, "left", "cut", True)
            sx = cx - b * sk / 2
            sy = ys - h * sk
            section_bars(sh, sx, sy, b, h, tn, bn, sk)
            sh.text((cx, ys + 1.2), f"{max(tn, 2)}-{tname}", 1.6, "center", "rebar")
            sh.text((cx, sy - 2.6), f"{max(bn, 2)}-{bname}", 1.6, "center", "rebar")
            if ss:
                sh.text((cx + b * sk / 2 + 0.8, sy + h * sk / 2 - 0.6),
                        f"ป.{sname}@{R.spacing(ss if frac == 0.5 else es)}" if len(cuts) > 1 else
                        f"ป.{sname}@{R.spacing(es)}/{R.spacing(ss)}", 1.4, "left", "rebar")
            sh.text((cx, sy - 5.4), f"ตัด {no}-{no}", 1.7, "center", "text", True)
            sec_h = max(sec_h, h * sk)
        sh.text(((pa + pb) / 2, ys - sec_h - 8.6), f"{b * 100:.0f}×{h * 100:.0f} ซม.", 1.6, "center", "struct")
    return ys - sec_h - 14


def s_beam_details(sh, E, lines):
    x0, y0, x1, y1 = D.drawing_area()
    y = y1 - 6
    for ln in lines:
        y = beam_profile(sh, E, ln, x0 + 4, y, x1 - x0 - 8)
    D.caption(sh, ((x0 + x1) / 2, y0 + 6), "รายละเอียดคาน", "1:30 (หน้าตัด 1:25)")


def beam_sheets(E, per_sheet_mm=None) -> list:
    """The beam lines shared out over sheets (as many as fit one under the
    other): [[line, …], …]."""
    lib = E["lib"]
    x0, y0, x1, y1 = D.drawing_area()
    room = (y1 - 6) - (y0 + 16)
    sheets, cur, used = [], [], 0.0
    for ln in beam_lines(E):
        spans = ln["spans"]
        total = spans[-1][1] - spans[0][0]
        k = min(1000.0 / 30, (x1 - x0 - 28) / max(total, 0.5))
        hmax = max(float(lib.get(m, {}).get("h", 0.4)) for _a, _b, m, _z in spans)
        sk = SECTION_K
        need = 20 + hmax * k + 10 + hmax * sk + 12
        if cur and used + need > room:
            sheets.append(cur)
            cur, used = [], 0.0
        cur.append(ln)
        used += need
    if cur:
        sheets.append(cur)
    return sheets


# ---- footings ------------------------------------------------------------------------

def s_footing_details(sh, E):
    """Every footing mark: plan above, section below (1:40)."""
    x0, y0, x1, y1 = D.drawing_area()
    lib = E["lib"]
    marks = sorted({f["mark"] for f in E["footings"]})
    stump_mark = next((s["mark"] for s in E["stumps"]), None)
    stump = lib.get(stump_mark, {"b": 0.2, "h": 0.2, "main": "4-DB12", "tie": "RB6@0.15"})
    k = 1000.0 / 40
    n = max(len(marks), 1)
    cw = (x1 - x0) / min(n, 4)
    for i, m in enumerate(marks[:8]):
        f = lib.get(m, {})
        w, l, t = float(f.get("w", 1.0)), float(f.get("l", 1.0)), float(f.get("t", 0.3))
        depth = float(f.get("depth") or 1.5)
        sand, lean = float(f.get("sand") or 0.05), float(f.get("lean") or 0.05)
        _n, bname, _d, sp = D._bars(f.get("bars"))
        nbar = int(round((w - 0.15) / sp)) + 1 if sp else 0
        row = i // 4
        cx = x0 + cw * (i % 4) + cw / 2
        top = y1 - 8 - row * 130
        # plan
        sh.rect(cx - w * k / 2, top - l * k, cx + w * k / 2, top, "struct", 0.4)
        sb = float(stump.get("b", 0.2))
        sh.rect(cx - sb * k / 2, top - l * k / 2 - sb * k / 2, cx + sb * k / 2, top - l * k / 2 + sb * k / 2,
                "struct", 0.3)
        D._dim_h(sh, cx - w * k / 2, cx + w * k / 2, top + 3, D.mm(w))
        D._dim_v(sh, cx - w * k / 2 - 3, top - l * k, top, D.mm(l))
        piles = int(f.get("piles") or 0)
        if piles:
            pb = float(f.get("pile_b") or 0.18)
            for j in range(piles):
                ang = 2 * math.pi * j / piles + (math.pi / 4 if piles == 4 else 0)
                rr = 0 if piles == 1 else min(w, l) * 0.28
                px, py = cx + rr * math.cos(ang) * k, top - l * k / 2 + rr * math.sin(ang) * k
                sh.rect(px - pb * k / 2, py - pb * k / 2, px + pb * k / 2, py + pb * k / 2, "struct", 0.18, True)
        # section
        base = top - l * k - 20 - (depth + t + sand + lean) * k * 0.0
        gy = base
        fb = gy - depth * k
        sh.line((cx - w * k / 2 - 8, gy), (cx + w * k / 2 + 8, gy), "struct", 0.3)
        sh.text((cx + w * k / 2 + 1, gy + 0.8), "ระดับดินเดิม", 1.6)
        sh.rect(cx - w * k / 2, fb - t * k, cx + w * k / 2, fb, "struct", 0.45)
        sh.rect(cx - sb * k / 2, fb, cx + sb * k / 2, gy + 6, "struct", 0.4)
        sh.rect(cx - w * k / 2 - 1, fb - t * k - lean * k, cx + w * k / 2 + 1, fb - t * k, "hatch", 0.18)
        sh.rect(cx - w * k / 2 - 1, fb - t * k - (lean + sand) * k, cx + w * k / 2 + 1,
                fb - t * k - lean * k, "hatch", 0.13, True)
        cov = 0.075 * k
        zb = fb - t * k + cov
        sh.poly([(cx - w * k / 2 + cov, zb + 4), (cx - w * k / 2 + cov, zb),
                 (cx + w * k / 2 - cov, zb), (cx + w * k / 2 - cov, zb + 4)], "rebar", 0.45, closed=False)
        for j in range(max(nbar, 2)):
            bx = cx - w * k / 2 + cov + (w * k - 2 * cov) * j / max(nbar - 1, 1)
            sh.circle((bx, zb + 0.9), 0.4, "rebar", 0.25)
        for s in (-1, 1):
            bx = cx + s * (sb * k / 2 - 1.0)
            sh.poly([(bx, gy + 6), (bx, zb + 1.6), (bx + s * 4, zb + 1.6)], "rebar", 0.4, closed=False)
        sh.text((cx + w * k / 2 + 1, zb + 1), f"{nbar}-{bname} ทั้งสองทาง", 1.7, "left", "rebar")
        sh.text((cx + w * k / 2 + 1, fb - t * k - (lean + sand) * k - 0.5),
                f"ทราย {sand:.2f} คอนกรีตหยาบ {lean:.2f}", 1.6)
        D._dim_v(sh, cx - w * k / 2 - 3, fb, gy, D.mm(depth))
        D._dim_v(sh, cx - w * k / 2 - 3, fb - t * k, fb, D.mm(t))
        sh.circle((cx, fb - t * k - (lean + sand) * k - 8), 3.0, "struct", 0.25)
        sh.text((cx, fb - t * k - (lean + sand) * k - 8.9), m, 2.2, "center", "struct", True)
        if piles:
            sh.text((cx, fb - t * k - (lean + sand) * k - 14), f"เสาเข็ม {piles} ต้น ยาว "
                    f"{float(f.get('pile_len') or 6):.2f} ม.", 1.8, "center")
    D.caption(sh, ((x0 + x1) / 2, y0 + 6), "รายละเอียดฐานราก", "1:40")


# ---- columns -------------------------------------------------------------------------

def column_ranges(E) -> list:
    """[(range title, [marks…])] from the stumps up, storey by storey."""
    out = []
    st = sorted({s["mark"] for s in E["stumps"]})
    if st:
        out.append(("ตอม่อ – พื้นชั้น 1", st))
    for f in range(E["n"]):
        ms = sorted({c["mark"] for c in E["columns"] if int(c.get("floor", 0)) == f})
        if ms:
            to = "หลังคา" if f == E["n"] - 1 else f"พื้นชั้น {f + 2}"
            out.append((f"พื้นชั้น {f + 1} – {to}", ms))
    return out


def column_section(sh, x, y, spec, mark, k=SECTION_K, seismic=False):
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    n, name = _count(spec.get("main"))
    w, hh = b * k, h * k
    sh.rect(x, y, x + w, y + hh, "struct", 0.4)
    c = 0.035 * k
    sh.rect(x + c * 0.7, y + c * 0.7, x + w - c * 0.7, y + hh - c * 0.7, "rebar", 0.18)
    D.stirrup_hooks(sh, x + w - c * 0.7, y + hh - c * 0.7, k, "rebar", 0.18)
    n = max(n, 4)
    # symmetric on the four faces, the 3-D's own places (owner 30 Dec «การกระจายเหล็กให้สมดุล สมมาตร»)
    from core import wanic_rc as R_
    pts = [(x + w / 2 + px * k, y + hh / 2 + py * k) for px, py in R_.column_bar_points(b, h, c / k, n)]
    for p in pts:
        sh.circle(p, 0.6, "rebar", 0.35)
    D._dim_h(sh, x, x + w, y + hh + 2, D.mm(b))
    D._dim_v(sh, x - 2.4, y, y + hh, D.mm(h))
    sh.text((x + w / 2, y - 3), f"{n}-{name}", 1.8, "center", "rebar")
    _n, tname, _d, ts = D._bars(spec.get("tie"))
    sh.circle((x + w / 2, y - 8), 2.6, "struct", 0.25)
    sh.text((x + w / 2, y - 8.8), mark, 2.0, "center", "struct", True)
    from core import wanic_rc as R
    sh.text((x + w / 2, y - 14), f"ป. {tname}@{R.spacing(ts)}" if ts else "", 1.7, "center", "rebar")
    if seismic and ts:                                # the seismic manual: closer over 50 cm at both ends
        sh.text((x + w / 2, y - 21), f"ปลาย {R.COL_END_ZONE * 100:.0f} ซม. @{R.spacing(min(ts, R.COL_END_S))}",
                1.5, "center", "rebar")
    sh.text((x + w / 2, y - 17.5), f"ขนาด {b * 100:.0f}×{h * 100:.0f} ซม.", 1.6, "center")


def s_column_details(sh, E):
    x0, y0, x1, y1 = D.drawing_area()
    lib = E["lib"]
    from core import wanic_seismic_detail as SD
    seis_ = bool(E.get("_data")) and SD.applies(E["_data"])
    y = y1 - 12
    for title, marks in column_ranges(E):
        sh.rect(x0 + 6, y - 2, x0 + 56, y + 5, "text", 0.3)
        sh.text((x0 + 31, y), title, 2.6, "center", "text", True)
        hmax = max(float(lib.get(m, {}).get("h", 0.2)) for m in marks) * SECTION_K
        for i, m in enumerate(marks):
            column_section(sh, x0 + 75 + i * 40, y - hmax + 6, lib.get(m, {}), m, seismic=seis_)
        y -= hmax + 32
        if y < y0 + 30:
            break
    D.caption(sh, ((x0 + x1) / 2, y0 + 6), "รายละเอียดเสา", "1:25")


# ---- slabs ---------------------------------------------------------------------------

def s_slab_details(sh, E):
    x0, y0, x1, y1 = D.drawing_area()
    lib = E["lib"]
    marks = sorted({s["mark"] for s in E["slabs"]})
    k = 1000.0 / 25
    y = y1 - 14
    for m in marks:
        spec = lib.get(m, {})
        t = float(spec.get("t", 0.10))
        _n, bname, _d, sp = D._bars(spec.get("bars"))
        ground = bool(spec.get("ground"))
        sh.circle((x0 + 8, y - t * k / 2), 3.0, "struct", 0.25)
        sh.text((x0 + 8, y - t * k / 2 - 0.9), m, 2.2, "center", "struct", True)
        xa = x0 + 18
        if ground:
            L = 2.0
            sh.rect(xa, y - t * k, xa + L * k, y, "struct", 0.4)
            sh.rect(xa, y - t * k - 0.05 * k, xa + L * k, y - t * k, "hatch", 0.13, True)
            sh.line((xa + 1, y - t * k / 2), (xa + L * k - 1, y - t * k / 2), "rebar", 0.4)
            sh.text((xa + L * k + 3, y - t * k / 2), f"{bname}@{_sp(sp)} ทั้งสองทาง (หรือตะแกรงเหล็ก)", 1.8)
            sh.text((xa + L * k + 3, y - t * k - 2.5), "พื้นวางบนดิน · ทรายอัดแน่นหนา 0.05 ม.", 1.7)
            D._dim_v(sh, xa - 2.5, y - t * k, y, D.mm(t))
            y -= t * k + 22
            continue
        L = 2.6                                          # two spans drawn short, labelled L
        tot = 2 * L
        kk = min(k, (x1 - xa - 30) / tot)
        sh.rect(xa, y - t * kk, xa + tot * kk, y, "struct", 0.4)
        for s in (0, 1, 2):                              # beams under the supports
            bx = xa + s * L * kk
            sh.rect(bx - 0.1 * kk, y - t * kk - 0.3 * kk, bx + 0.1 * kk, y - t * kk, "struct", 0.35)
        cb = 0.025 * kk
        sh.line((xa + 1, y - t * kk + cb), (xa + tot * kk - 1, y - t * kk + cb), "rebar", 0.4)
        for s in (0, 1, 2):
            bx = xa + s * L * kk
            a = max(xa + 1, bx - L / 4 * kk)
            b_ = min(xa + tot * kk - 1, bx + L / 4 * kk)
            sh.line((a, y - cb), (b_, y - cb), "rebar", 0.4)
            if s == 1:
                sh.text(((a + bx) / 2, y + 1.2), "L/4", 1.6, "center", "dim")
                sh.text(((b_ + bx) / 2, y + 1.2), "L/4", 1.6, "center", "dim")
        sh.text((xa + L * kk / 2, y - t * kk - 14), f"เหล็กล่าง {bname}@{_sp(sp)}", 1.7, "center", "rebar")
        sh.text((xa + L * kk, y + 4.0), f"เหล็กบน {bname}@{_sp(sp)}", 1.7, "center", "rebar")
        D._dim_v(sh, xa + tot * kk + 2.5, y - t * kk, y, D.mm(t))
        sh.text((xa + tot * kk + 6, y - t * kk - 3), "L = ช่วงสั้นของแผ่นพื้น", 1.6, "left")
        y -= t * kk + 26
        if y < y0 + 26:
            break
    D.caption(sh, ((x0 + x1) / 2, y0 + 6), "รายละเอียดพื้น", "1:25")


def s_typical_beam(sh, E):
    """รายละเอียดการเสริมเหล็กคานทั่วไป: where the bars stop (L/4 top over
    the supports, L/5 bottom), the cantilever, laps; and the structural notes."""
    from core import wanic_rc as R
    x0, y0, x1, y1 = D.drawing_area()
    k = 1000.0 / 50
    xa, yb = x0 + 20, y1 - 80
    L1, L2, h = 5.0, 1.8, 0.5
    tot = L1 + L2
    sh.rect(xa, yb, xa + tot * k, yb + h * k, "struct", 0.4)
    for s in (0, L1):
        bx = xa + s * k
        sh.rect(bx - 0.1 * k, yb - 12, bx + 0.1 * k, yb, "struct", 0.35)
        sh.rect(bx - 0.1 * k, yb + h * k, bx + 0.1 * k, yb + h * k + 10, "struct", 0.35, True)
    c = 1.2
    sh.line((xa - 1, yb + h * k - c), (xa + tot * k - 1, yb + h * k - c), "rebar", 0.45)
    sh.line((xa - 1, yb + c), (xa + L1 * k + 0.1 * k, yb + c), "rebar", 0.45)
    sh.line((xa + L1 * k, yb + c), (xa + tot * k - 1, yb + c), "rebar", 0.45)
    sh.line((xa, yb + h * k - c - 1), (xa + L1 / 4 * k, yb + h * k - c - 1), "rebar", 0.45)
    sh.line((xa + (L1 - L1 / 4) * k, yb + h * k - c - 1), (xa + tot * k - 1, yb + h * k - c - 1), "rebar", 0.45)
    sh.line((xa + L1 / 5 * k, yb + c + 1), (xa + (L1 - L1 / 5) * k, yb + c + 1), "rebar", 0.45)
    for t_ in range(int(tot / 0.2)):
        tx = xa + (0.1 + t_ * 0.2) * k
        sh.line((tx, yb + c), (tx, yb + h * k - c), "rebar", 0.13)
    for a, b_, lab, yy in ((0, L1 / 4, "L1/4", yb + h * k + 14), (L1 - L1 / 4, L1, "L1/4", yb + h * k + 14),
                           (0, L1 / 5, "L1/5", yb - 18), (L1 - L1 / 5, L1, "L1/5", yb - 18),
                           (0, L1, "L1", yb + h * k + 20), (L1, tot, "L2 (คานยื่น)", yb + h * k + 20)):
        pa, pb = xa + a * k, xa + b_ * k
        sh.line((pa, yy), (pb, yy), "dim", 0.13)
        sh.text(((pa + pb) / 2, yy + 0.8), lab, 2.0, "center", "dim")
    notes = ["เหล็กบนเสริมพิเศษเหนือหัวเสา ยื่นเข้าช่วงคาน L/4 ทั้งสองข้าง (L = ช่วงคานด้านนั้น)",
             "เหล็กล่างเสริมพิเศษกลางช่วง หยุดห่างหัวเสา L/5 · เหล็กมุมบนและล่างวิ่งตลอดแนว",
             "คานยื่น: เหล็กบนวิ่งตลอดช่วงยื่นและยึดเข้าช่วงใน ไม่น้อยกว่าช่วงยื่น หรือ L1/4",
             "ระยะต่อทาบเหล็กรับแรงดึง: " + R.lap_text() +
             " · ไม่ต่อทาบเหล็กบนกลางช่วงและเหล็กล่างที่หัวเสา",
             "ปลอกช่วง L/4 จากหัวเสาให้ใช้ระยะตามแบบ ช่วงกลางคานไม่เกิน d/2",
             "ระยะหุ้มคอนกรีต: " + R.cover_text(),
             R.bend_text()]
    yn = D.notes_block(sh, x0 + 10, yb - 32, "ข้อกำหนดการเสริมเหล็กคานทั่วไป", notes, 2.4, 120)
    if yn - (y0 + 16) >= 70:
        slab_opening_detail(sh, x0 + 30, yn - 10)
    D.caption(sh, ((x0 + x1) / 2, y0 + 6), "รายละเอียดการเสริมเหล็กคานทั่วไป", "1:50")


def slab_opening_detail(sh, x, ytop, k=1000.0 / 40):
    """การเสริมเหล็กรอบช่องเปิดในพื้น (A01 S-03, ACI 318 / วสท.): the bars the opening cuts put back
    beside it, 2-DB12 trimmers along every side running past the corners by the lap (≥ 0.60 m), 2-DB12
    diagonals across each corner — plan at 1:40, with the rule. Returns the y below it."""
    from core import wanic_rc as R
    lap = max(0.60, R.lap_length(R.parse_bar("DB12")))
    o = 0.80                                              # a typical opening, m
    m = lap + 0.25
    W = o + 2 * m
    ox, oy = x + m * k, ytop - (m + o) * k                # the opening's lower-left, paper
    sh.rect(x, ytop - W * k, x + W * k, ytop, "struct", 0.18, True)
    sh.rect(ox, oy, ox + o * k, oy + o * k, "struct", 0.45)
    sh.line((ox, oy), (ox + o * k, oy + o * k), "struct", 0.13)
    sh.line((ox, oy + o * k), (ox + o * k, oy), "struct", 0.13)
    off = 0.08 * k
    for d_ in (off, off + 2.0):                           # 2 trimmers each side
        sh.line((ox - lap * k, oy - d_), (ox + (o + lap) * k, oy - d_), "rebar", 0.45)
        sh.line((ox - lap * k, oy + o * k + d_), (ox + (o + lap) * k, oy + o * k + d_), "rebar", 0.45)
        sh.line((ox - d_, oy - lap * k), (ox - d_, oy + (o + lap) * k), "rebar", 0.45)
        sh.line((ox + o * k + d_, oy - lap * k), (ox + o * k + d_, oy + (o + lap) * k), "rebar", 0.45)
    h = 0.60 * k / math.sqrt(2)                           # half of a 1.20 m diagonal, each axis
    for cx_, cy_, sx, sy in ((ox, oy, -1, -1), (ox + o * k, oy, 1, -1), (ox, oy + o * k, -1, 1),
                             (ox + o * k, oy + o * k, 1, 1)):
        for e in (0.0, 1.8):                              # across the corner, outside the trimmers
            mx, my = cx_ + sx * (off + 5 + e), cy_ + sy * (off + 5 + e)
            sh.line((mx - h * sx, my + h * sy), (mx + h * sx, my - h * sy), "rebar", 0.45)
    D._dim_h(sh, ox, ox + o * k, ytop + 3, f"{o * 1000:.0f}")
    D._dim_h(sh, ox + o * k, ox + (o + lap) * k, ytop - W * k - 3, f"≥{lap * 1000:.0f}")
    tx = x + W * k + 8
    lines = [f"1. เหล็กเสริมรอบช่องเปิด 2-DB12 ทุกด้าน ยาวเลยมุมช่องเปิดไม่น้อยกว่า {lap:.2f} ม.",
             "2. เหล็กทแยงมุม 2-DB12 ยาว 1.20 ม. ทุกมุม วางทั้งตะแกรงบนและล่าง",
             "3. เหล็กพื้นที่ถูกช่องเปิดตัด ให้เสริมคืนรอบช่องเปิดไม่น้อยกว่าจำนวนที่ถูกตัด",
             "4. ช่องเปิดเกิน 1.00 ม. หรือช่องเปิดที่ตัดคาน ให้วิศวกรออกแบบคานรับขอบช่องเปิด",
             "5. ท่องานระบบผ่านพื้นให้ฝังปลอกท่อ (SLEEVE) ก่อนเทคอนกรีต ห้ามเจาะภายหลัง"]
    yy = D.notes_block(sh, tx, ytop - 2, "การเสริมเหล็กรอบช่องเปิดในพื้น", lines, 2.2, 70)
    D.caption(sh, (x + W * k / 2, ytop - W * k - 12), "แปลนเสริมเหล็กรอบช่องเปิดพื้น", "1:40")
    return min(ytop - W * k - 16, yy)
