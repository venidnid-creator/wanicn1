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


def nonlinear(model, x0, sd, tol=1e-7) -> dict:
    """Observation equations that are not linear (Taylor, then x = (JᵀWJ)⁻¹JᵀWL until the correction vanishes, the
    slides' five steps). ``model(x)`` gives (J, L = observed − computed); ``sd`` the standard deviation of each reading."""
    import numpy as np
    x, w = np.array(x0, float), 1 / np.array(sd, float) ** 2
    if len(w) < len(x):
        raise ValueError(f"ค่าที่วัดมี {len(w)} ค่า ไม่พอหาตัวไม่ทราบค่า {len(x)} ตัว")
    for step in range(1, 51):
        J, L = model(x)
        A = J * np.sqrt(w)[:, None]
        size = np.linalg.norm(A, axis=0)
        if not size.all() or np.linalg.matrix_rank(A / size, tol=1e-9) < len(x):
            raise ValueError("ค่าที่วัดไม่พอตรึงตำแหน่งทุกจุด — เพิ่มระยะ มุม หรืออะซิมุท")
        Q = np.linalg.inv(A.T @ A)
        dx = Q @ (J.T @ (w * L))
        x = x + dx
        if np.abs(dx).max() < tol:
            break
        if not np.isfinite(x).all():
            raise ValueError("คำนวณไม่ลู่เข้า — ตรวจค่าที่วัดและพิกัดประมาณ")
    else:
        raise ValueError("คำนวณไม่ลู่เข้า — ตรวจค่าที่วัดและพิกัดประมาณ")
    J, L = model(x)
    v = -L                                        # adjusted − observed
    r = len(w) - len(x)
    s0 = math.sqrt(float(np.sum(w * v * v)) / r) if r else None
    qv = 1 / w - np.einsum("ij,jk,ik->i", J, Q, J)
    return {"x": x, "v": v, "Q": Q, "qv": qv, "w": w, "r": r, "s0": s0, "steps": step}


DIST, ANGLE, AZIMUTH = "ระยะ", "มุม", "อะซิมุท"


def _az(a, b) -> float:
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


def _approximate(known: dict, obs, names) -> dict:
    """Rough coordinates of the new points: polar from a known station, else two directions crossing."""
    at = dict(known)
    while True:
        lost = [k for k in names if k not in at]
        if not lost:
            return at
        for p in lost:
            rays, dist = [], {}
            for o in obs:
                s, f, t = o["at"], o["from"], o["to"]
                if o["kind"] == DIST and p in (s, t) and (s if p == t else t) in at:
                    dist[s if p == t else t] = o["value"]
                elif o["kind"] == AZIMUTH and p == t and s in at:
                    rays.append((s, o["value"]))
                elif o["kind"] == AZIMUTH and p == s and t in at:
                    rays.append((t, o["value"] + 180))
                elif o["kind"] == ANGLE and s in at and p == t and f in at:
                    rays.append((s, _az(at[s], at[f]) + o["value"]))
                elif o["kind"] == ANGLE and s in at and p == f and t in at:
                    rays.append((s, _az(at[s], at[t]) - o["value"]))
            for s, a in rays:
                if s in dist:
                    a = math.radians(a)
                    at[p] = (at[s][0] + dist[s] * math.sin(a), at[s][1] + dist[s] * math.cos(a))
                    break
            else:
                for (s, a), (q, b) in ((i, j) for i in rays for j in rays if i[0] != j[0]):
                    a, b = math.radians(a), math.radians(b)
                    turn = math.sin(b - a)
                    if abs(turn) > .05:
                        dE, dN = at[q][0] - at[s][0], at[q][1] - at[s][1]
                        k = (dN * math.sin(b) - dE * math.cos(b)) / turn
                        at[p] = (at[s][0] + k * math.sin(a), at[s][1] + k * math.cos(a))
                        break
            if p in at:
                break
        else:
            raise ValueError(f"หาพิกัดประมาณของ {', '.join(lost)} ไม่ได้ — กรอกพิกัดประมาณของจุดนั้นและเลือก «ประมาณ»")


def plane_network(fixed: dict, obs, rough=None) -> dict:
    """A network of distances (m), clockwise angles and azimuths (°) on the plane.

    ``fixed``: {name: (E, N)}; ``obs``: (kind, at, from, to, value, sd) with sd in mm for a distance and in seconds for
    a direction; ``from`` is the back-sight of an angle and is empty for the others."""
    import numpy as np
    rows, names = [], []
    for i, (kind, s, f, t, value, sd) in enumerate(obs, 1):
        if kind not in (DIST, ANGLE, AZIMUTH):
            raise ValueError(f"ค่าที่วัดแถวที่ {i}: ชนิดต้องเป็น {DIST} {ANGLE} หรือ {AZIMUTH}")
        ends = [s, t] + ([f] if kind == ANGLE else [])
        if not all(ends):
            raise ValueError(f"ค่าที่วัดแถวที่ {i}: กรอกชื่อจุดไม่ครบ")
        if len(set(ends)) < len(ends):
            raise ValueError(f"ค่าที่วัดแถวที่ {i}: ชื่อจุดซ้ำกัน")
        if not sd > 0 or (kind == DIST and not value > 0):
            raise ValueError(f"ค่าที่วัดแถวที่ {i}: ระยะและ σ ต้องมากกว่า 0")
        rows.append({"kind": kind, "at": s, "from": f if kind == ANGLE else "", "to": t, "value": value, "sd": sd})
        names += [k for k in ends if k not in fixed and k not in names]
    if not fixed:
        raise ValueError("ต้องมีหมุดที่ทราบพิกัดอย่างน้อย 1 หมุด")
    if not names:
        raise ValueError("ไม่มีจุดใหม่ให้หาพิกัด")
    used = {o[k] for o in rows for k in ("at", "from", "to")}
    lost = [k for k in [*fixed, *(rough or {})] if k not in used]
    if lost:
        raise ValueError(f"จุด {', '.join(lost)} ไม่มีค่าที่วัดเชื่อม — ตรวจชื่อจุด")
    start = _approximate({**(rough or {}), **fixed}, rows, names)
    base = np.array(next(iter(fixed.values())), float)            # small numbers keep the arithmetic exact
    col = {k: 2 * i for i, k in enumerate(names)}

    def model(x):
        at = {k: np.array(c, float) - base for k, c in fixed.items()}
        at.update((k, x[i:i + 2]) for k, i in col.items())
        J, L = np.zeros((len(rows), len(x))), np.zeros(len(rows))

        def add(i, s, t, sign, along):
            d = at[t] - at[s]
            q = float(d @ d)
            if q < 1e-6:
                raise ValueError(f"จุด {s} และ {t} อยู่ที่เดียวกัน — ตรวจค่าที่วัด")
            g = d / math.sqrt(q) if along else np.array([d[1], -d[0]]) / q
            for k, c in ((t, sign), (s, -sign)):
                if k in col:
                    J[i, col[k]:col[k] + 2] += c * g
            return math.sqrt(q) if along else math.atan2(d[0], d[1])
        for i, o in enumerate(rows):
            if o["kind"] == DIST:
                L[i] = o["value"] - add(i, o["at"], o["to"], 1, True)
            else:
                a = add(i, o["at"], o["to"], 1, False)
                if o["kind"] == ANGLE:
                    a -= add(i, o["at"], o["from"], -1, False)
                L[i] = math.remainder(math.radians(o["value"]) - a, math.tau)
        return J, L
    sec = math.radians(1 / 3600)
    unit = [.001 if o["kind"] == DIST else sec for o in rows]
    n = nonlinear(model, [c for k in names for c in np.array(start[k]) - base], [o["sd"] * u for o, u in zip(rows, unit)])
    k0 = n["s0"] if n["r"] else 1.0               # nothing to spare: the σ typed in
    points = {k: {"E": float(c[0]), "N": float(c[1]), "fixed": True} for k, c in fixed.items()}
    for k, i in col.items():
        q = n["Q"][i:i + 2, i:i + 2] * k0 * k0
        ee, nn, en = float(q[0, 0]), float(q[1, 1]), float(q[0, 1])
        half = math.hypot(ee - nn, 2 * en) / 2
        points[k] = {"E": float(n["x"][i] + base[0]), "N": float(n["x"][i + 1] + base[1]), "fixed": False,
                     "sE": math.sqrt(ee), "sN": math.sqrt(nn), "a": math.sqrt((ee + nn) / 2 + half),
                     "b": math.sqrt(max((ee + nn) / 2 - half, 0)),
                     "az": math.degrees(math.atan2(2 * en, nn - ee) / 2) % 180}
    for i, o in enumerate(rows):
        o["v"] = float(n["v"][i]) / unit[i]
        o["adj"] = o["value"] + (o["v"] / 1000 if o["kind"] == DIST else o["v"] / 3600)
        spare = n["qv"][i] * n["w"][i] > 1e-9
        o["t"] = abs(n["v"][i]) / (n["s0"] * math.sqrt(n["qv"][i])) if n["r"] and n["s0"] > 1e-9 and spare else None
    return {"n": len(rows), "u": len(n["x"]), "r": n["r"], "s0": n["s0"], "steps": n["steps"], "points": points, "obs": rows}
