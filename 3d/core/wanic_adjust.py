# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""การปรับแก้แบบลีสท์สแควร์ — from «สถิติและคณิตศาสตร์ประยุกต์ในงานสำรวจ»: repeated measurements and a levelling network by
observation equations, weight 1/L; the slides' loop (Ghilani & Wolf, fig. 5.8) and their standard-error table are the tests.
"""
from __future__ import annotations

import math


def repeated(values) -> dict:
    """The mean, the standard deviation of one reading and of the mean, and the 95 % of the slides (1.960 σ)."""
    n = len(values)
    if n < 2:
        raise ValueError("ต้องมีค่าวัดซ้ำอย่างน้อย 2 ค่า")
    m = sum(values) / n
    vv = sum((m - x) ** 2 for x in values)
    s = math.sqrt(vv / (n - 1))
    return {"n": n, "mean": m, "vv": vv, "s": s, "sm": s / math.sqrt(n), "e95": 1.960 * s / math.sqrt(n),
            "v": [m - x for x in values]}


def level_network(fixed: dict, lines) -> dict:
    """fixed: {name: level}; lines: (from, to, height difference m, length km)."""
    import numpy as np
    if not fixed:
        raise ValueError("ต้องมีหมุดที่ทราบค่าระดับอย่างน้อย 1 หมุด")
    if not lines:
        raise ValueError("ต้องมีสายระดับอย่างน้อย 1 สาย")
    near = {}
    for a, b, _d, L in lines:
        if not L > 0:
            raise ValueError(f"สาย {a} → {b}: ระยะต้องมากกว่า 0")
        if a == b:
            raise ValueError(f"สาย {a} → {b}: หมุดต้นและปลายเป็นหมุดเดียวกัน")
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    lost = [k for k in fixed if k not in near]
    if lost:
        raise ValueError(f"หมุด {', '.join(lost)} ไม่มีสายระดับเชื่อม — ตรวจชื่อหมุด")
    seen, todo = set(fixed), list(fixed)
    while todo:
        for b in near[todo.pop()] - seen:
            seen.add(b)
            todo.append(b)
    lost = [k for k in near if k not in seen]
    if lost:
        raise ValueError(f"หมุด {', '.join(lost)} ไม่ต่อกับหมุดที่ทราบค่า")
    names = [k for k in near if k not in fixed]
    at = {k: i for i, k in enumerate(names)}
    n, u = len(lines), len(names)
    A, l, w = np.zeros((n, u)), np.zeros(n), np.array([1 / x[3] for x in lines])
    for i, (a, b, d, _L) in enumerate(lines):
        l[i] = d
        for k, s in ((b, 1), (a, -1)):
            if k in at:
                A[i, at[k]] = s
            else:
                l[i] -= s * fixed[k]
    Q = np.linalg.inv(A.T @ (A * w[:, None])) if u else np.zeros((0, 0))
    x = Q @ (A.T @ (w * l))
    v = A @ x - l
    r = n - u
    s0 = math.sqrt(float(np.sum(w * v * v)) / r) if r else None
    h = dict(fixed)
    h.update((k, float(x[i])) for k, i in at.items())
    qv = 1 / w - np.einsum("ij,jk,ik->i", A, Q, A)
    out = []
    for i, (a, b, d, L) in enumerate(lines):
        t = abs(v[i]) / (s0 * math.sqrt(qv[i])) if r and s0 > 1e-12 and qv[i] > 1e-9 / w[i] else None
        out.append({"from": a, "to": b, "dh": d, "km": L, "v": float(v[i]), "adj": d + float(v[i]), "t": t})
    return {"n": n, "u": u, "r": r, "s0": s0, "levels": h, "lines": out,
            "sd": {k: s0 * math.sqrt(Q[i, i]) if r else None for k, i in at.items()}}
