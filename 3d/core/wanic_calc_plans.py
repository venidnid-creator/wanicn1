# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แปลนประกอบรายการคำนวณ (course review, 9 Dec — the backups a Thai calc book carries, drawn by hand in
the course): for every floor

- the slab panels with their marks, the 45° lines that share a panel's load to its beams and the load;
- the beams with their marks, the uniform load and the point loads other beams put on them;
- the columns with the plan area each carries (tributary) and the load that goes down;

then the footing plan (each footing's load in tonnes, its size, the mesh or the piles), the table of the
load each column takes floor by floor (น้ำหนักลงเสา) and whether the building is งานวิศวกรรมควบคุม
(กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 · ข้อบังคับสภาวิศวกร พ.ศ. 2551)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen

from core import wanic_calc as C
from core import wanic_rc as R

SLAB_FILL = QColor("#EEF2FF")
LINE45 = QColor("#9CA3AF")
BEAM = QColor("#B45309")
COL = QColor("#111827")
LOADC = QColor("#DC2626")


# ---- controlled work ----------------------------------------------------------------------

def control_work(data, res_all=None) -> dict:
    """งานวิศวกรรมควบคุม (กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 ข้อ (๑)): a building 3 storeys or more,
    a storey 4 m or taller, or a beam span of 5 m or more. The designer then needs a civil engineering
    licence — ภาคีวิศวกรโยธา up to 4 storeys with no storey over 5 m (every beam span), not a public
    building, and in the seismic areas only after the earthquake-design training, else สามัญ / วุฒิ
    (ข้อบังคับสภาวิศวกร ว่าด้วยหลักเกณฑ์ … สาขาวิศวกรรมโยธา พ.ศ. 2566 ข้อ 7 (1) (ก), (ฎ))."""
    from core import wanic_building as B
    used, _sk = B.stacked(data)
    s = B.settings_of(data)
    storeys = max(len(used), 1)
    fh = float(s.get("floor_h", 3.0))
    span = 0.0
    for m in (res_all or {}).get("members") or []:
        if m.group == "beam" and getattr(m, "diagram", None) is not None:
            span = max([span] + [sp.L for sp in getattr(m.diagram, "spans", [])])
    if not span:                                       # the beams between their columns (a car port's added column
        import math as _m                              # splits its side — owner 31 Dec), else the rooms' sides
        try:
            span = max((_m.dist(b["p0"], b["p1"]) for b in B.elements(data)["beams"]), default=0.0)
        except Exception:                              # noqa: BLE001 — a plan the elements cannot read
            span = 0.0
    if not span:
        for f in used:
            for rm in f["rooms"]:
                span = max(span, float(rm["w"]), float(rm["d"]))
    # a dome / boxing camp (review 30 Dec: «1 ชั้น 3.00 ม. ช่วง 0.00 ม. → ไม่เป็นงานวิศวกรรมควบคุม» for a 20 m frame
    # on 6 m columns): its span and its column height count
    from core import wanic_boxing as BXf
    facts = BXf.job_facts(data)
    if facts and not any(fl.get("rooms") for fl in used):
        fh = max(float(f_["eave"]) for f_ in facts)          # the steel columns' height is the storey
    for f_ in facts:
        span = max(span, float(f_["span"]))
    why = []
    if storeys >= 3:
        why.append(f"สูง {storeys} ชั้น (≥ 3 ชั้น)")
    if fh >= 4.0 - 1e-9:
        why.append(f"ชั้นสูง {fh:.2f} ม. (≥ 4 ม.)")
    if span >= 5.0 - 1e-9:
        why.append(f"ช่วงคาน {span:.2f} ม. (≥ 5 ม.)")
    controlled = bool(why)
    if not controlled:
        level = "ไม่เป็นงานวิศวกรรมควบคุม — ผู้ออกแบบไม่ต้องมีใบอนุญาต (แนะนำให้วิศวกรโยธาตรวจ)"
    elif storeys <= 4 and fh <= 5.0 + 1e-9:
        level = ("ภาคีวิศวกรโยธาขึ้นไป (ข้อบังคับสภาวิศวกร 2566: สูงไม่เกิน 4 ชั้น ชั้นสูงไม่เกิน 5 ม. ช่วงคานทุกขนาด "
                 "ไม่เป็นอาคารสาธารณะ)")
        try:
            from core import wanic_seismic_detail as SD
            if SD.applies(data):
                level += " · พื้นที่แผ่นดินไหว: ภาคีวิศวกรต้องผ่านการอบรมออกแบบต้านทานแผ่นดินไหว"
        except Exception:                                        # noqa: BLE001
            pass
    else:
        level = "สามัญวิศวกรโยธาขึ้นไป (เกินขอบเขตภาคีวิศวกร)"
    return {"storeys": storeys, "floor_h": fh, "span": span, "controlled": controlled, "why": why,
            "level": level}


def control_page(bk, data, res_all, b_):
    from core.wanic_calc_book import GREEN, ORANGE
    cw = control_work(data, res_all)
    bk.page("ขอบเขตงานวิศวกรรมควบคุม และผู้ลงนาม", "Control")
    rows = [("รายการ", "ค่าของอาคารนี้", "เกณฑ์งานวิศวกรรมควบคุม"),
            ("จำนวนชั้น", f"{cw['storeys']} ชั้น", "ตั้งแต่ 3 ชั้นขึ้นไป"),
            ("ความสูงชั้นมากที่สุด", f"{cw['floor_h']:.2f} ม.", "ชั้นใดชั้นหนึ่งสูงตั้งแต่ 4 ม. ขึ้นไป"),
            ("ช่วงคานยาวที่สุด", f"{cw['span']:.2f} ม.", "ช่วงคานตั้งแต่ 5 ม. ขึ้นไป"),
            ("ผล", ("เป็นงานวิศวกรรมควบคุม — " + ", ".join(cw["why"]), ORANGE) if cw["controlled"]
             else ("ไม่เป็นงานวิศวกรรมควบคุม", GREEN), ""),
            ("ผู้ออกแบบและคำนวณต้องเป็น", cw["level"], ""),
            ("ผู้ลงนามในเล่มนี้", f"{b_.get('engineer', '')} · {b_.get('qualification', '')}"
             + (f" · ใบอนุญาต {b_.get('license', '')} {b_.get('license_no', '')}" if b_.get("license_no") else
                " · (ยังไม่ได้กรอกเลขใบอนุญาต)"), "")]
    bk.table(14, 36, [70, 190, 110], rows, 10, left=True)
    if cw["controlled"] and not b_.get("license_no"):
        bk.text(14, 36 + len(rows) * 10 + 6, 370, 8,
                "⚠ งานนี้เป็นงานวิศวกรรมควบคุม: ต้องให้วิศวกรโยธาผู้ได้รับใบอนุญาตตามระดับข้างต้นตรวจและลงนาม "
                "ก่อนยื่นขออนุญาต", 6.0, QColor("#DC2626"))
    bk.text(14, 240, 380, 6, "อ้างอิง: กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 (อาคาร ข้อ ๑) · ข้อบังคับสภาวิศวกร "
            "ว่าด้วยหลักเกณฑ์และคุณสมบัติของผู้ประกอบวิชาชีพวิศวกรรมควบคุม สาขาวิศวกรรมโยธา พ.ศ. 2551", 5.0)


# ---- the plans ----------------------------------------------------------------------------

class _Frame:
    """Plan metres → page millimetres, fitted into a box."""

    def __init__(self, bk, x0, y0, x1, y1, box=(14.0, 34.0, 290.0, 232.0)):
        self.bk = bk
        bx0, by0, bx1, by1 = box
        sx = (bx1 - bx0) / max(x1 - x0, 1e-6)
        sy = (by1 - by0) / max(y1 - y0, 1e-6)
        self.s = min(sx, sy)
        self.ox = bx0 + ((bx1 - bx0) - (x1 - x0) * self.s) / 2 - x0 * self.s
        self.oy = by1 - ((by1 - by0) - (y1 - y0) * self.s) / 2 + y0 * self.s     # y up on the plan

    def X(self, x):
        return (self.ox + x * self.s) * self.bk.mm

    def Y(self, y):
        return (self.oy - y * self.s) * self.bk.mm

    def P(self, x, y):
        return QPointF(self.X(x), self.Y(y))


def _free_spot(x0, y0, x1, y1, segs, tags=(), half=(0.0, 0.0)):
    """A point in the room for its mark: the centre, or the quarter point farthest from the
    beams running through it (a room larger than the grid has beams across its middle)."""
    def gap(px, py):
        g = 1e9
        for ax, line, a, b in segs:
            if ax == "x":
                dx = max(a - px, 0.0, px - b)
                g = min(g, math.hypot(dx, py - line) if dx else abs(py - line))
            else:
                dy = max(a - py, 0.0, py - b)
                g = min(g, math.hypot(dy, px - line) if dy else abs(px - line))
        return g
    w, d = x1 - x0, y1 - y0
    cands = [(x0 + w * fx, y0 + d * fy) for fy in (0.5, 0.25, 0.75, 0.15, 0.85) for fx in (0.5, 0.25, 0.75)]
    hx, hy = half

    def clear(c):
        """The label (±hx across, 0…2hy above the point) off every column tag (16 Dec «ไม่ให้ทับกัน»)."""
        return all(c[0] + hx <= a or c[0] - hx >= b or c[1] + 2 * hy <= lo or c[1] >= hi for a, lo, b, hi in tags)
    best = max(cands, key=lambda c: (clear(c), round(gap(*c), 2), -abs(c[0] - x0 - w / 2) - abs(c[1] - y0 - d / 2)))
    return best


def _extent(data):
    from core import wanic_building as B
    used, _sk = B.stacked(data)
    xs, ys = [], []
    for f in used:
        for rm in f["rooms"]:
            xs += [rm["x"], rm["x"] + rm["w"]]
            ys += [rm["y"], rm["y"] + rm["d"]]
    if not xs:
        return 0.0, 0.0, 1.0, 1.0
    return min(xs) - 0.6, min(ys) - 0.6, max(xs) + 0.6, max(ys) + 0.6


def tributary(nodes, rooms) -> dict:
    """The plan area (m²) each column node carries: half way to the next column line each way, only the
    quarters that fall inside a room (the grid of the house)."""
    xs = sorted({round(x, 3) for x, _y in nodes})
    ys = sorted({round(y, 3) for _x, y in nodes})

    def inside(x, y):
        return any(rm["x"] - 1e-6 <= x <= rm["x"] + rm["w"] + 1e-6 and rm["y"] - 1e-6 <= y <= rm["y"] + rm["d"] + 1e-6
                   for rm in rooms)
    out = {}
    for x, y in nodes:
        x, y = round(x, 3), round(y, 3)
        i, j = xs.index(x), ys.index(y)
        left = (x - xs[i - 1]) / 2 if i > 0 else 0.0
        right = (xs[i + 1] - x) / 2 if i < len(xs) - 1 else 0.0
        down = (y - ys[j - 1]) / 2 if j > 0 else 0.0
        up = (ys[j + 1] - y) / 2 if j < len(ys) - 1 else 0.0
        a = full = 0.0
        for dx, sx in ((left, -1), (right, 1)):
            for dy, sy in ((down, -1), (up, 1)):
                if dx > 0 and dy > 0:
                    full += dx * dy
                    if inside(x + sx * dx / 2, y + sy * dy / 2):
                        a += dx * dy
        out[(x, y)] = (a, full)
    # rooms that do not cover the column grid (a drawn plan whose rooms stop at the wall faces, a roof
    # level with no slab) gave «A 0.00» on every column (10 Dec review): then the plain half-way areas
    if not any(a for a, _f in out.values()):
        return {k: f for k, (_a, f) in out.items()}
    return {k: a for k, (a, _f) in out.items()}


def _arrow(p, at: QPointF, mm, color):
    p.setPen(QPen(color, 1.4))
    p.drawLine(QPointF(at.x(), at.y() - 6 * mm), at)
    p.drawLine(at, QPointF(at.x() - 1.2 * mm, at.y() - 2 * mm))
    p.drawLine(at, QPointF(at.x() + 1.2 * mm, at.y() - 2 * mm))


def key_plan_pages(bk, res_all, data):
    """One plan per floor (top down): slabs + 45° lines, beams + loads, columns + tributary areas."""
    from core import wanic_building as B
    from core.wanic_calc_book import BLUE, INK
    E = B.elements(data)
    lib = E["lib"]
    b_ = res_all["basis"]
    n = E["n"]
    f_ = (sum(C.factors(b_)) / 2.0) or 1.0
    x0, y0, x1, y1 = _extent(data)
    rooms_of = {}
    for sl in E["slabs"]:
        rooms_of.setdefault(sl.get("floor", 0), []).append(sl)
    beams_of = {}
    for m in res_all["members"]:
        d = getattr(m, "diagram", None)
        if m.group == "beam" and d is not None and hasattr(d, "line"):
            beams_of.setdefault(int(getattr(d, "level", 0)), []).append(d)
    cards_of = {}
    for c in res_all.get("cards") or []:
        cards_of.setdefault(int(c["floor"]), []).append(c)
    levels = sorted(set(rooms_of) | set(beams_of), reverse=True)
    segs_of = {}
    for lv in levels:
        name = "คานรับหลังคา" if lv >= n else ("ชั้นล่าง / คานคอดิน" if lv == 0 else f"ชั้น {lv + 1}")
        bk.page(f"แปลนประกอบ — {name}", f"Plan-{lv + 1}")
        # the plan as large as the page lets it (16 Dec «ไม่ให้ทับกัน»): down to the foot of the sheet left of
        # the signature, the legend at the right
        fr = _Frame(bk, x0, y0, x1, y1, box=(30.0, 36.0, 278.0, 272.0))
        p, mm = bk.p, bk.mm
        legend = []
        # slabs: the panel, its 45° lines, the mark and the load
        if lv not in segs_of:
            segs_of[lv] = []
            for d in beams_of.get(lv, []):
                a = float(getattr(d, "lo", 0.0))
                b2 = a + sum(sp_.L for sp_ in d.spans)
                segs_of[lv].append((d.axis, d.line, a, b2))
        # the column tags of this plan (right of and under each column), which a slab mark keeps off
        tags_ = [(c["x"], c["y"] - 9.0 / fr.s, c["x"] + 36.0 / fr.s, c["y"])
                 for c in (cards_of.get(lv - 1, []) if lv > 0 else cards_of.get(-1, []))]
        for d in beams_of.get(lv, []):                # and the beam labels
            pos = float(getattr(d, "lo", 0.0))
            for sp_ in d.spans:
                mid_ = pos + sp_.L / 2
                if d.axis == "x":
                    tags_.append((mid_ - 18.0 / fr.s, d.line, mid_ + 18.0 / fr.s, d.line + 5.0 / fr.s))
                else:
                    tags_.append((d.line - 37.0 / fr.s, mid_ - 6.5 / fr.s, d.line, mid_ - 1.5 / fr.s))
                pos += sp_.L
        for sl in rooms_of.get(lv, []):
            rm, sp = sl["room"], lib.get(sl["mark"], {})
            ax0, ay0, ax1, ay1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
            r = QRectF(fr.P(ax0, ay1), fr.P(ax1, ay0))
            p.fillRect(r, SLAB_FILL)
            p.setPen(QPen(LINE45, 0.8, Qt.DashLine))
            S = min(rm["w"], rm["d"])
            if rm["w"] / max(rm["d"], 1e-6) >= 2 or rm["d"] / max(rm["w"], 1e-6) >= 2:
                pass                                        # one way: the load goes to the long sides
            elif rm["w"] >= rm["d"]:
                ya = ay0 + S / 2
                p.drawLine(fr.P(ax0, ay0), fr.P(ax0 + S / 2, ya))
                p.drawLine(fr.P(ax0, ay1), fr.P(ax0 + S / 2, ya))
                p.drawLine(fr.P(ax1, ay0), fr.P(ax1 - S / 2, ya))
                p.drawLine(fr.P(ax1, ay1), fr.P(ax1 - S / 2, ya))
                p.drawLine(fr.P(ax0 + S / 2, ya), fr.P(ax1 - S / 2, ya))
            else:
                xa = ax0 + S / 2
                p.drawLine(fr.P(ax0, ay0), fr.P(xa, ay0 + S / 2))
                p.drawLine(fr.P(ax1, ay0), fr.P(xa, ay0 + S / 2))
                p.drawLine(fr.P(ax0, ay1), fr.P(xa, ay1 - S / 2))
                p.drawLine(fr.P(ax1, ay1), fr.P(xa, ay1 - S / 2))
                p.drawLine(fr.P(xa, ay0 + S / 2), fr.P(xa, ay1 - S / 2))
            if B.is_precast(sp):
                d_ = B.precast_dir(sp, rm)
                q = C.precast_choice(sp, float(rm["w"] if d_ == "x" else rm["d"]),
                                     b_["finish"] + b_["ll_floor"])["own"] + b_["finish"] + b_["ll_floor"]
            else:
                q = float(sp.get("t", 0.10)) * b_["concrete"] + b_["finish"] + b_["ll_floor"]
            ph_ = abs(fr.Y(ay1) - fr.Y(ay0)) / mm
            pw_ = abs(fr.X(ax1) - fr.X(ax0)) / mm
            narrow = ph_ < 32.0                        # a balcony, a corridor: one line, the mark and w
            lw_ = min(pw_ - 6, 40.0)
            cx, cy = _free_spot(ax0, ay0, ax1, ay1, segs_of.get(lv, []), tags_,
                                ((lw_ / 2 if narrow else 20.0) / fr.s, (2.5 if narrow else 10.0) / fr.s))
            if narrow:
                t_ = f"{sl['mark']} · w {q:,.0f} กก./ตร.ม."
                bk.text(fr.X(cx) / mm - lw_ / 2, fr.Y(cy) / mm - 5, lw_, 5, t_,
                        bk.fit(t_, lw_, 4.6), BLUE, Qt.AlignCenter, bold=True)
            else:
                bk.text(fr.X(cx) / mm - 20, fr.Y(cy) / mm - 10, 40, 5, sl["mark"], 5.6, BLUE,
                        Qt.AlignCenter, bold=True)
                bk.text(fr.X(cx) / mm - 20, fr.Y(cy) / mm - 5, 40, 5, f"w {q:,.0f} กก./ตร.ม.", 4.4, INK, Qt.AlignCenter)
        # beams: the line, the mark, the uniform load and the point loads on it
        for d in beams_of.get(lv, []):
            pos = float(getattr(d, "lo", 0.0))
            p.setPen(QPen(BEAM, 2.2))
            for sp_ in d.spans:
                a, b2 = pos, pos + sp_.L
                pa = fr.P(a, d.line) if d.axis == "x" else fr.P(d.line, a)
                pb = fr.P(b2, d.line) if d.axis == "x" else fr.P(d.line, b2)
                p.setPen(QPen(BEAM, 2.2))
                p.drawLine(pa, pb)
                mid = QPointF((pa.x() + pb.x()) / 2, (pa.y() + pb.y()) / 2)
                w_s = sp_.w / f_
                # along x: centred above the line · along y: right-aligned left of the line, so the
                # column labels (right of and under each column) never sit on them
                # each label inside its own span / clear of the next beam line to the left (a 1.2 m
                # corridor: two lines' labels ran over each other, 16 Dec)
                t_b = f"{d.mark} {w_s:,.0f} กก./ม."
                if d.axis == "x":
                    lw_ = max(min(36.0, sp_.L * fr.s - 2.0), 10.0)
                    bk.text(mid.x() / mm - lw_ / 2, mid.y() / mm - 4.6, lw_, 4, t_b, bk.fit(t_b, lw_, 3.8, 0.3),
                            BEAM, Qt.AlignCenter)
                else:
                    ym_ = a + sp_.L / 2
                    left_ = [d.line - ln_ for ax_, ln_, a_, b_2 in segs_of.get(lv, [])
                             if ax_ == "y" and ln_ < d.line - 1e-6 and a_ - 1e-6 <= ym_ <= b_2 + 1e-6]
                    lw_ = max(min([36.0] + [g_ * fr.s - 3.0 for g_ in left_]), 10.0)
                    bk.text(mid.x() / mm - lw_ - 1, mid.y() / mm + 2, lw_, 4, t_b, bk.fit(t_b, lw_, 3.8, 0.3),
                            BEAM, Qt.AlignRight | Qt.AlignVCenter)
                for at, P_ in getattr(sp_, "P", []) or []:
                    xp = a + at
                    q_ = fr.P(xp, d.line) if d.axis == "x" else fr.P(d.line, xp)
                    _arrow(p, q_, mm, LOADC)
                    bk.text(q_.x() / mm - 12, q_.y() / mm - 10, 24, 4, f"P {P_ / f_:,.0f} กก.", 3.8, LOADC,
                            Qt.AlignCenter)
                    legend.append(P_)
                pos = b2
        # columns under this floor: the tributary area and the load going down
        cards = cards_of.get(lv - 1, []) if lv > 0 else cards_of.get(-1, [])
        nodes = [(c["x"], c["y"]) for c in cards]
        rooms = [sl["room"] for sl in rooms_of.get(lv, [])] or [sl["room"] for sl in rooms_of.get(lv - 1, [])]
        trib = tributary(nodes, rooms) if nodes else {}
        for c in cards:
            q_ = fr.P(c["x"], c["y"])
            sz = 2.4 * mm
            p.fillRect(QRectF(q_.x() - sz / 2, q_.y() - sz / 2, sz, sz), COL)
            A = trib.get((round(c["x"], 3), round(c["y"], 3)), 0.0)
            # the tag stops short of the next column to the right on its row (0.25 m apart in some
            # plans: the two tags ran over each other, 16 Dec)
            nx_ = [fr.P(o["x"], o["y"]).x() / mm for o in cards
                   if o is not c and abs(fr.P(o["x"], o["y"]).y() - q_.y()) / mm < 9.0 and fr.P(o["x"], o["y"]).x() > q_.x() + 0.5]
            tw_ = max(min([34.0] + [v - q_.x() / mm - 2.5 for v in nx_]), 10.0)
            t1_, t2_ = f"{c['mark']} A {A:.2f} ตร.ม.", f"P {c['P'] / f_ / 1000:,.2f} ตัน"
            bk.text(q_.x() / mm + 1.5, q_.y() / mm + 1, tw_, 4, t1_, bk.fit(t1_, tw_, 3.8, 0.3), INK)
            bk.text(q_.x() / mm + 1.5, q_.y() / mm + 4.5, tw_, 4, t2_, bk.fit(t2_, tw_, 3.8, 0.3), LOADC)
        # the legend on the right
        lx = 296
        bk.text(lx, 36, 100, 6, "สัญลักษณ์", 5.6, INK, bold=True)
        p.fillRect(QRectF(lx * mm, 44 * mm, 8 * mm, 5 * mm), SLAB_FILL)
        bk.text(lx + 10, 43.5, 90, 6, "พื้น · เส้นประ = แบ่งน้ำหนัก 45°", 4.6)
        p.setPen(QPen(BEAM, 2.2))
        p.drawLine(QPointF(lx * mm, 53.5 * mm), QPointF((lx + 8) * mm, 53.5 * mm))
        bk.text(lx + 10, 51, 90, 6, "คาน · น้ำหนักแผ่ (ใช้งาน) กก./ม.", 4.6)
        _arrow(p, QPointF((lx + 4) * mm, 64 * mm), mm, LOADC)
        bk.text(lx + 10, 58.5, 90, 6, "แรงจุดจากคานซอย/ผนัง (ใช้งาน)", 4.6)
        p.fillRect(QRectF((lx + 3) * mm, 67 * mm, 2.4 * mm, 2.4 * mm), COL)
        bk.text(lx + 10, 65.5, 90, 6, "เสา · A พื้นที่รับน้ำหนัก · P ลงเสา", 4.6)
        for k_, ln in enumerate(["น้ำหนักใช้งาน = น้ำหนักที่คำนวณ",
                                 "÷ ตัวคูณเฉลี่ย" + (f" ({f_:.2f})" if f_ != 1.0 else ""),
                                 "พื้นที่รับน้ำหนักเสา: ครึ่งระยะถึงเสา",
                                 "ข้างเคียงทุกทิศ เฉพาะส่วนที่อยู่ในห้อง"]):
            bk.text(lx, 76 + k_ * 5, 100, 5, ln, 4.4)


def footing_plan_page(bk, res_all, data):
    """แปลนฐานราก: every footing at its place with its load (t), the size, the mesh or the piles."""
    from core import wanic_calc_cards as CC
    from core.wanic_calc_book import BLUE, INK
    rows = CC.footing_rows(res_all, data)
    if not rows:
        return
    bk.page("แปลนฐานราก — น้ำหนักลงตอม่อ ขนาด เหล็ก", "Plan-F")
    x0, y0, x1, y1 = _extent(data)
    fr = _Frame(bk, x0, y0, x1, y1, box=(14.0, 34.0, 255.0, 232.0))
    p, mm = bk.p, bk.mm
    marks = {}
    rects_ = [QRectF(fr.P(r["x"] - r["w"] / 2, r["y"] + r["l"] / 2), fr.P(r["x"] + r["w"] / 2, r["y"] - r["l"] / 2))
              for r in rows]
    for i_r, r in enumerate(rows):
        w, l = r["w"], r["l"]
        rect = rects_[i_r]
        # the mark and the load right of the footing, stopping short of the next footing (16 Dec)
        gaps_ = [(o.left() - rect.right()) / mm - 1.5 for o in rects_
                 if o.left() > rect.right() and o.top() < rect.top() + 8 * mm and o.bottom() > rect.top() - 2 * mm]
        lw_ = max(min([30.0] + gaps_), 9.0)
        p.setPen(QPen(INK, 1.0))
        p.setBrush(QColor("#F3F4F6"))
        p.drawRect(rect)
        p.setBrush(Qt.NoBrush)
        c = r.get("c", 0.2)
        p.fillRect(QRectF(fr.P(r["x"] - c / 2, r["y"] + c / 2), fr.P(r["x"] + c / 2, r["y"] - c / 2)), INK)
        if r["piles"]:                                        # the piles under the cap
            from core import wanic_building as B
            sp_ = {"piles": r["piles"], "w": w, "l": l, "pile_e": r.get("pile_e")}
            p.setPen(QPen(QColor("#6B7280"), 0.8))
            for px_, py_ in B.pile_points(sp_, r["x"], r["y"]):
                q_ = fr.P(px_, py_)
                p.drawEllipse(q_, 1.1 * mm, 1.1 * mm)
        bk.text(rect.right() / mm + 0.5, rect.top() / mm - 1, lw_, 4, r["mark"], bk.fit(r["mark"], lw_, 4.6, 0.3), BLUE,
                bold=True)
        t_p = f"{r['P'] / 1000:,.2f} ตัน"
        bk.text(rect.right() / mm + 0.5, rect.top() / mm + 3, lw_, 4, t_p, bk.fit(t_p, lw_, 4.0, 0.3), LOADC)
        marks.setdefault(r["mark"], r)
    tab = [("ฐาน", "กว้าง×ยาว×หนา (ม.)", "เหล็กตะแกรง", "เข็ม / ดิน")]
    for mk, r in sorted(marks.items()):
        bar = r["bar"]
        tab.append((mk, f"{r['w']:.2f}×{r['l']:.2f}×{r['t']:.2f}",
                    f"{bar.kind}{bar.d}@{R.spacing(bar.s)} ({r['nbar']} เส้น)" if bar and bar.s else "-",
                    f"{r['piles']} ต้น ({r.get('ptype', 'P1')})" if r["piles"] else f"q {r['soil'] / 1000:g} ตัน/ตร.ม."))
    bk.table(294, 36, [14, 30, 34, 26], tab, 6.5, left=True)
    bk.text(294, 36 + len(tab) * 6.5 + 3, 104, 6, "ตัวเลขสีแดง = น้ำหนักใช้งานที่ลงตอม่อ (ตัน)", 4.4, LOADC)


def column_load_pages(bk, res_all, data):
    """ตารางน้ำหนักลงเสา: each column line, the load each floor adds (service, t), the stump, the footing's
    own weight and the total on the footing — the course's backup table."""
    from core import wanic_building as B
    from core.wanic_calc_book import BLUE
    cards = res_all.get("cards") or []
    if not cards:
        return
    b_ = res_all["basis"]
    f_ = (sum(C.factors(b_)) / 2.0) or 1.0
    E = B.elements(data)
    lib = E["lib"]
    by = {}
    for c in cards:
        by.setdefault((round(c["x"], 3), round(c["y"], 3)), {})[int(c["floor"])] = c
    floors = sorted({int(c["floor"]) for c in cards}, reverse=True)
    foot = {}
    for f in E["footings"]:
        sp = lib.get(f["mark"], {})
        w, l, t = (float(sp.get(k, 0) or 0) for k in ("w", "l", "t"))
        foot[(round(f["x"], 3), round(f["y"], 3))] = (f["mark"], w * l * t * b_["concrete"])
    heads = ["เสา (x, y)"] + [("ตอม่อ" if fl < 0 else f"ชั้น {fl + 1}") for fl in floors] + ["ฐานราก (นน.ฐาน)",
                                                                                          "รวมลงฐาน"]
    rows = []
    for (x, y), byf in sorted(by.items()):
        mark = byf[max(byf)]["mark"] + (f"/{byf[-1]['mark']}" if -1 in byf and max(byf) >= 0 else "")
        cells = [f"{mark} ({x:.2f}, {y:.2f})"]
        above = 0.0
        for fl in floors:
            c = byf.get(fl)
            if c is None:
                cells.append("-")
                continue
            P = c["P"] / f_
            cells.append(f"{(P - above) / 1000:,.2f} (Σ {P / 1000:,.2f})")
            above = P
        fm, fw = foot.get((x, y), ("-", 0.0))
        cells.append(f"{fm} {fw / 1000:,.2f}")
        cells.append((f"{(above + fw) / 1000:,.2f}", BLUE))
        rows.append(tuple(cells))
    per = 26
    wcol = max(30.0, min(52.0, 300.0 / max(len(floors), 1)))
    widths = [44] + [wcol] * len(floors) + [34, 24]
    for start in range(0, len(rows), per):
        bk.page("ตารางน้ำหนักลงเสา แยกชั้น (ตัน, ใช้งาน)", f"ColLoad-{start // per + 1}")
        bk.table(10, 34, widths, [tuple(heads)] + rows[start:start + per], 7.0, left=False)
        bk.text(10, 34 + (min(per, len(rows) - start) + 1) * 7.0 + 3, 380, 6,
                "แต่ละชั้น: น้ำหนักที่ชั้นนั้นเพิ่มลงเสา (Σ = สะสมจากหลังคาถึงชั้นนั้น) · ฐานราก: น้ำหนักตัวฐาน · "
                "รวมลงฐาน = Σ ถึงตอม่อ + น้ำหนักฐาน", 4.8)
