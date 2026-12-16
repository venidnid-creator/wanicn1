"""แผนภาพแรงกระทำและแรงปฏิกิริยา (action – reaction) ในรายการคำนวณ (owner, 10 Dec: «ชุดรายการคำนวณโครงสร้าง
ผมต้องการให้มี แผ่นกราฟ ทั้งหมด ตามทฤษฎี การออกแบบ เพื่อให้ผู้ใช้ ได้มองเห็นภาพพฤติกรรมแรงแอกชั่น และ รีแอกชั่น»).

For every member the analysis solved as a beam (roof members: purlins, rafters, ridge, tie beams …;
floor and roof beams), the most stressed one of each mark gets a panel of four pictures, as a
textbook draws them:

1. แผนภาพวัตถุอิสระ (free body): the loads acting (uniform, part-length, point) and the support
   reactions pushing back, each arrow with its value; the equilibrium check ΣFy = 0 beside it.
2. แผนภาพแรงเฉือน (SFD) — V(x), with its largest value.
3. แผนภาพโมเมนต์ดัด (BMD) — M(x), sagging and hogging, with their largest values.
4. รูปการโก่งตัว (deflected shape, not to scale) — from integrating the curvature M/EI twice with the
   member at rest on its supports; the inflection points where the moment changes sign.

The numbers are the analysis' own (``BeamResult``): the picture is the calculation drawn.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF

INK = QColor("#111827")
RED = QColor("#DC2626")
BLUE = QColor("#2563EB")
GREEN = QColor("#16A34A")
GREY = QColor("#9CA3AF")
LOAD = QColor("#7C3AED")


def _deflected(res) -> list:
    """v(x) up-positive, from v'' = M (EI = 1), zero at the supports (least squares when more than
    two; a single support — a cantilever — fixed there)."""
    xs, M = res.xs, res.M
    th, v = [0.0], [0.0]
    for i in range(1, len(xs)):
        dx = xs[i] - xs[i - 1]
        th.append(th[-1] + (M[i] + M[i - 1]) / 2 * dx)
        v.append(v[-1] + (th[-1] + th[-2]) / 2 * dx)
    sup = list(getattr(res, "supports", None) or [])
    if not sup:
        sup = [xs[0], xs[-1]]

    def at(arr, x):
        for i in range(1, len(xs)):
            if xs[i] >= x - 1e-9:
                t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]) if xs[i] > xs[i - 1] else 1.0
                return arr[i - 1] + (arr[i] - arr[i - 1]) * t
        return arr[-1]
    if len(sup) == 1:
        s0 = sup[0]
        a, b = at(th, s0), at(v, s0)
        return [vi - b - a * (x - s0) for x, vi in zip(xs, v)]
    # v + c0 + c1 x = 0 at the supports (least squares)
    n = len(sup)
    sx = sum(sup)
    sxx = sum(s * s for s in sup)
    sv = sum(at(v, s) for s in sup)
    sxv = sum(s * at(v, s) for s in sup)
    det = n * sxx - sx * sx or 1.0
    c0 = -(sxx * sv - sx * sxv) / det
    c1 = -(n * sxv - sx * sv) / det
    return [vi + c0 + c1 * x for x, vi in zip(xs, v)]


def _loads_total(res) -> float:
    tot = 0.0
    for sp in res.spans:
        tot += sp.w * sp.L + sum(P for _a, P in sp.P) + sum(w * (b - a) for a, b, w in sp.U)
    return tot


def _arrow(p, x, y0, y1, col, width=1.1, head=1.3):
    """An arrow from (x, y0) to (x, y1) in page units, its head at y1."""
    p.setPen(QPen(col, width))
    p.drawLine(QPointF(x, y0), QPointF(x, y1))
    s = 1 if y1 > y0 else -1
    p.setBrush(col)
    p.drawPolygon(QPolygonF([QPointF(x, y1), QPointF(x - head * 0.6, y1 - s * head),
                             QPointF(x + head * 0.6, y1 - s * head)]))
    p.setBrush(Qt.NoBrush)


def panel(bk, x0, y0, w, h, res, title: str, note: str = "") -> None:
    """The four pictures of one member in the box (x0, y0, w, h) — book units (mm-like)."""
    mm, p = bk.mm, bk.p
    p.setPen(QPen(QColor("#D1D5DB"), 1))
    p.drawRect(QRectF(x0 * mm, y0 * mm, w * mm, h * mm))
    bk.text(x0 + 2, y0 + 1, w - 4, 6, title, 6.0, INK)
    L = res.xs[-1] or 1.0
    # the facts beside the pictures
    sup = list(getattr(res, "supports", None) or [])
    R = list(res.reactions or [])
    W = _loads_total(res)
    lines = [f"ช่วง {len(res.spans)} · ยาวรวม {L:.2f} ม."]
    for i, sp in enumerate(res.spans[:4]):
        extra = ""
        if sp.P:
            extra += " + P " + ", ".join(f"{P:,.0f}" for _a, P in sp.P[:3])
        lines.append(f"ช่วง {i + 1}: L {sp.L:.2f} ม. w {sp.w:,.1f} กก./ม.{extra}")
    lines.append("แรงปฏิกิริยา (กก.):")
    for i, r in enumerate(R[:6]):
        lines.append(f"   R{i + 1} = {r:,.1f}" + (f"  ที่ x = {sup[i]:.2f}" if i < len(sup) else ""))
    lines.append(f"ΣFy = 0: ΣR = {sum(R):,.1f} ≈ ΣW = {W:,.1f}")
    lines.append(f"Vmax = {res.Vmax:,.1f} กก.")
    lines.append(f"M+ สูงสุด = {max(res.Mmax, 0):,.1f} · M− สูงสุด = {abs(min(res.Mmin, 0)):,.1f} กก.-ม.")
    if note:
        lines.append(note)
    for i, t in enumerate(lines[:15]):
        bk.text(x0 + 2, y0 + 8 + i * 5.2, 96, 5, t, 4.4, INK)
    left, right = (x0 + 100) * mm, (x0 + w - 14) * mm

    def X(x):
        return left + (right - left) * x / L
    fr = (0.35, 0.23, 0.24, 0.18)                   # the free body needs room for its arrows
    labels = ("1 แผนภาพวัตถุอิสระ (แรงกระทำ ↓ · แรงปฏิกิริยา ↑)", "2 แผนภาพแรงเฉือน V (กก.)",
              "3 แผนภาพโมเมนต์ดัด M (กก.-ม.)", "4 รูปการโก่งตัว (ไม่ตามมาตราส่วน)")
    top = y0 + 7
    for k in range(4):
        rh = (h - 9) * fr[k]
        bk.text(x0 + 100, top, 150, 4.6, labels[k], 4.4, QColor("#374151"))
        if k == 0:
            base = (top + rh * 0.44) * mm
            _fbd(bk, X, base, res, sup, R)
        elif k == 1:                                  # + shear up
            base = (top + rh * 0.58) * mm
            _curve(bk, X, base, rh * 0.30 * mm, res.xs, res.V, BLUE, 1, "V", ymin=top + 5)
        elif k == 2:                                  # + (sagging) moment drawn on the tension side, below
            base = (top + rh * 0.45) * mm
            _curve(bk, X, base, rh * 0.32 * mm, res.xs, res.M, RED, -1, "M", ymin=top + 5)
        else:
            base = (top + rh * 0.45) * mm
            v = _deflected(res)
            _curve(bk, X, base, rh * 0.30 * mm, res.xs, v, GREEN, 1, "δ", fill=False, ymin=top + 5)
            # inflection points (M changes sign) — where the shape turns over
            for i in range(1, len(res.M)):
                a, b = res.M[i - 1], res.M[i]
                if a * b < 0 and abs(a - b) > 1e-6:
                    t = a / (a - b)
                    xi = res.xs[i - 1] + (res.xs[i] - res.xs[i - 1]) * t
                    p.setPen(QPen(GREEN, 0.8))
                    p.drawEllipse(QPointF(X(xi), base), 0.7 * mm, 0.7 * mm)
            for s in sup:
                p.setPen(QPen(INK, 0.8))
                p.drawPolygon(QPolygonF([QPointF(X(s), base), QPointF(X(s) - 1.1 * mm, base + 1.8 * mm),
                                         QPointF(X(s) + 1.1 * mm, base + 1.8 * mm)]))
        top += rh


def _fbd(bk, X, base, res, sup, R):
    mm, p = bk.mm, bk.p
    p.setPen(QPen(INK, 2.0))
    p.drawLine(QPointF(X(0), base), QPointF(X(res.xs[-1]), base))
    x = 0.0
    big = max([sp.w for sp in res.spans] + [1.0])
    for sp in res.spans:
        if sp.w > 0:
            hh = 3.2 * mm * (0.5 + 0.5 * sp.w / big)
            c = QColor(LOAD)
            c.setAlpha(45)
            p.fillRect(QRectF(X(x), base - hh - 0.6 * mm, X(x + sp.L) - X(x), hh), c)
            n = max(2, int((X(x + sp.L) - X(x)) / (4 * mm)))
            for i in range(n + 1):
                xx = X(x) + (X(x + sp.L) - X(x)) * i / n
                _arrow(p, xx, base - hh - 0.6 * mm, base - 0.6 * mm, LOAD, 0.6, 0.9 * mm)
            bk.text(X(x) / mm, (base - hh) / mm - 5.2, (X(x + sp.L) - X(x)) / mm, 4.6,
                    f"w {sp.w:,.0f} กก./ม." if X(x + sp.L) - X(x) > 22 * mm else f"{sp.w:,.0f}", 4.2, LOAD, Qt.AlignCenter)
        for a_, P in sp.P:
            _arrow(p, X(x + a_), base - 7 * mm, base - 0.6 * mm, RED, 1.2, 1.3 * mm)
            bk.text(X(x + a_) / mm + 0.6, base / mm - 8.5, 26, 4.4, f"P {P:,.0f}", 4.2, RED)
        for a_, b_, wu in sp.U:
            c = QColor(LOAD)
            c.setAlpha(90)
            p.fillRect(QRectF(X(x + a_), base - 5.0 * mm, X(x + b_) - X(x + a_), 1.4 * mm), c)
        x += sp.L
    placed = []
    for i, s in enumerate(sup):
        r = R[i] if i < len(R) else 0.0
        cx = X(s)
        p.setPen(QPen(INK, 0.9))
        p.drawPolygon(QPolygonF([QPointF(cx, base + 0.8 * mm), QPointF(cx - 1.4 * mm, base + 3.0 * mm),
                                 QPointF(cx + 1.4 * mm, base + 3.0 * mm)]))
        if r >= 0:
            _arrow(p, cx, base + 7.8 * mm, base + 3.4 * mm, BLUE, 1.4, 1.4 * mm)
        else:
            _arrow(p, cx, base + 3.4 * mm, base + 7.8 * mm, BLUE, 1.4, 1.4 * mm)
        # the value under its arrow; a neighbour too close drops a line
        lab_x = min(max(cx / mm - 11, X(0) / mm - 4), X(res.xs[-1]) / mm - 18)
        lvl = 1 if placed and lab_x - placed[-1][0] < 23 and placed[-1][1] == 0 else 0
        placed.append((lab_x, lvl))
        bk.text(lab_x, base / mm + 8.2 + lvl * 4.4, 22, 4.4, f"R{i + 1} {r:,.0f}", 4.2, BLUE, Qt.AlignCenter)


def _curve(bk, X, base, amp, xs, vals, col, sgn, sym, fill=True, ymin=-1e9):
    """``ymin`` (mm): no value label above it — the row's own caption sits there."""
    mm, p = bk.mm, bk.p
    big = max([abs(v) for v in vals] + [1e-9])
    sc = amp / big
    p.setPen(QPen(GREY, 0.7))
    p.drawLine(QPointF(X(xs[0]), base), QPointF(X(xs[-1]), base))
    pts = [QPointF(X(x), base - sgn * v * sc) for x, v in zip(xs, vals)]
    if fill:
        c = QColor(col)
        c.setAlpha(40)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(X(xs[0]), base)] + pts + [QPointF(X(xs[-1]), base)]))
        p.setBrush(Qt.NoBrush)
    p.setPen(QPen(col, 1.3, Qt.SolidLine if fill else Qt.DashLine))
    p.drawPolyline(QPolygonF(pts))
    if sym == "δ":
        i = max(range(len(vals)), key=lambda j: abs(vals[j]))
        bk.text(min(max(pts[i].x() / mm - 22, X(xs[0]) / mm + 2), X(xs[-1]) / mm - 46),
                max(pts[i].y() / mm + (0.6 if vals[i] < 0 else -5.4), ymin), 44, 4.6,
                f"โก่งมากสุดที่ x = {xs[i]:.2f} ม.", 4.2, col, Qt.AlignCenter)
        return
    for i in {max(range(len(vals)), key=lambda j: vals[j]), min(range(len(vals)), key=lambda j: vals[j])}:
        if abs(vals[i]) < 1e-6:
            continue
        up = (-sgn * vals[i]) < 0
        xl = min(max(pts[i].x() / mm - 15, X(xs[0]) / mm + 2), X(xs[-1]) / mm - 32)
        bk.text(xl, max(pts[i].y() / mm + (-5.2 if up else 0.6), ymin), 30, 4.6,
                f"{sym} = {vals[i]:,.0f}", 4.3, col, Qt.AlignCenter)


def _picks(members, groups, limit):
    best = {}
    for m in members:
        if m.group not in groups or getattr(m, "diagram", None) is None:
            continue
        res = m.diagram
        if not getattr(res, "xs", None) or len(res.xs) < 2:
            continue
        mk = m.name.split(" ", 1)[0]
        if mk not in best or m.ratio > best[mk].ratio:
            best[mk] = m
    return sorted(best.values(), key=lambda m: m.name)[:limit]


def pages(bk, members, groups, title: str, tag: str, limit: int = 12, first: int = 1) -> int:
    """Two members a page; returns the pages written (numbered from ``first``)."""
    picks = _picks(members, groups, limit)
    n = 0
    for start in range(0, len(picks), 2):
        bk.page(title, f"{tag}-{start // 2 + first}")
        n += 1
        for i, m in enumerate(picks[start:start + 2]):
            ok = "ผ่าน" if m.ok else "ไม่ผ่าน"
            panel(bk, 12, 32 + i * 106, 380, 102, m.diagram, f"{m.name}  ·  ใช้กำลัง {m.ratio * 100:,.0f} % ({ok})")
    return n
