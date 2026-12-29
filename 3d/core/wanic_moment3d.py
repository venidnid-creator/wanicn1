# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แผนภาพโมเมนต์ / แรงเฉือนบนโมเดล 3 มิติ (owner 29 Dec «ทำแผนภาพโมเมนต์ต่อ»): every beam run of the analysis
gets its bending-moment (or shear) diagram drawn in the vertical plane through the beam, in the chosen load case —

* ``U``     the design case of the calc book (factored: 1.4D + 1.7L by SDM, D + L by WSD) — the same numbers;
* ``DL+LL`` the service load D + L;  ``DL`` the dead load alone;  ``LL`` the live load alone —
  from ``wanic_calc.load_cases`` on the very spans of the calc.

The moment is drawn on the tension side (sagging below the beam, hogging above), the shear positive up; red the
positive part, blue the negative; the largest values of each run written beside their peaks (กก.-ม. / กก.). One scale
for the whole building, so the diagrams compare at a glance. The pieces are tagged ``part = "diagram"`` — never in
the BOQ, removed with the button."""
from __future__ import annotations

import math

from core import wanic_building as B

PART = "diagram"

COMBOS = (
    ("U", "กรณีออกแบบ (ตามรายการคำนวณ)"),
    ("DL+LL", "น้ำหนักใช้งาน D + L"),
    ("DL", "น้ำหนักบรรทุกคงที่ D"),
    ("LL", "น้ำหนักบรรทุกจร L"),
)
KINDS = (("M", "โมเมนต์ดัด (กก.-ม.)"), ("V", "แรงเฉือน (กก.)"))

POS = (0.86, 0.15, 0.15)                       # red: + (sagging moment / upward shear)
NEG = (0.15, 0.39, 0.92)                       # blue: −
TEXT = (0.10, 0.10, 0.12)
DEPTH = 0.80                                   # the largest value of the building drawn this far from the beam (m)


def _series(res, name, combo, kind):
    """(xs, values) of one beam run in ``combo`` — ``None`` when that case is not available."""
    from core import wanic_calc as C
    br = (res.get("beams") or {}).get(name)
    if br is None:
        return None
    if combo == "U":
        return list(br.xs), list(br.M if kind == "M" else br.V)
    lc = C.load_cases(br.spans)
    if not lc:
        return None
    parts = [lc["DL"], lc["LL"]] if combo == "DL+LL" else [lc[combo]]
    xs = list(parts[0].xs)
    vals = [sum((p.M if kind == "M" else p.V)[i] for p in parts) for i in range(len(xs))]
    return xs, vals


def runs(res, combo="U", kind="M") -> list:
    """[{name, mark, level, axis, line, a0, xs, vals}] of every beam run with its diagram."""
    out = []
    for r in res.get("beam_runs") or []:
        s = _series(res, r["name"], combo, kind)
        if not s or not r.get("segs"):
            continue
        a0 = min(min(seg[0]) for seg in r["segs"])
        out.append({"name": r["name"], "mark": r["mark"], "level": r["level"], "axis": r["axis"],
                    "line": float(r["line"]), "a0": a0, "xs": s[0], "vals": s[1]})
    return out


def extremes(rs) -> tuple:
    """((largest +, run name), (largest −, run name)) over the runs."""
    hi = max(((max(r["vals"]), r["name"]) for r in rs), default=(0.0, ""))
    lo = min(((min(r["vals"]), r["name"]) for r in rs), default=(0.0, ""))
    return hi, lo


def _text_mesh(text, origin, along, up, height=0.13):
    """A flat text in the vertical plane: ``along`` the reading direction, ``up`` the letters' up."""
    from PySide6.QtGui import QVector3D
    from core.mesh import Mesh
    from core.text3d import build_text_mesh
    src = build_text_mesh(text, bold=True, height=height, thickness=0.0)
    out = Mesh()
    o = QVector3D(*origin)
    ax, uy = QVector3D(*along), QVector3D(*up)
    for f in src.faces:
        try:
            loop = [o + ax * v.x() + uy * v.y() for v in f.vertices]
            out.add_face(loop)
        except Exception:                                   # noqa: BLE001 - a degenerate glyph face
            continue
    return out


def _num(v, kind):
    return f"{v:+,.0f}" if abs(v) >= 10 else f"{v:+,.1f}"


def diagram_groups(data, res=None, combo="U", kind="M", depth=DEPTH, labels=True) -> tuple:
    """(groups, summary) — the diagrams of every beam run as 3-D pieces (lifted like the model), and
    {"runs", "max": (value, name), "min": (value, name), "scale" m per unit}."""
    from PySide6.QtGui import QVector3D
    from core import wanic_calc as C
    from core.group import Group
    from core.mesh import Mesh
    res = res if res is not None else C.analyse(data)
    rs = runs(res, combo, kind)
    E = B.elements(data)
    H, lib = float(E["H"]), E["lib"]
    peak = max((abs(v) for r in rs for v in r["vals"]), default=0.0)
    scale = depth / peak if peak > 1e-9 else 0.0
    sign = -1.0 if kind == "M" else 1.0                     # moment on the tension side: + (sagging) below
    unit = "กก.-ม." if kind == "M" else "กก."
    what = dict(KINDS)[kind].split(" (")[0]
    case = dict(COMBOS)[combo]
    groups = []
    for r in rs:
        h = float((lib.get(r["mark"]) or {}).get("h") or 0.40)
        zc = r["level"] * H - h / 2
        if r["axis"] == "x":
            def P(a, z, r=r):
                return QVector3D(r["a0"] + a, r["line"], z)
            along = (1.0, 0.0, 0.0)
        else:
            def P(a, z, r=r):
                return QVector3D(r["line"], r["a0"] + a, z)
            along = (0.0, 1.0, 0.0)
        meshes = {1: Mesh(), -1: Mesh()}
        xs, vs = r["xs"], r["vals"]
        for i in range(len(xs) - 1):
            a, b, va, vb = xs[i], xs[i + 1], vs[i], vs[i + 1]
            if b - a < 1e-9:
                continue
            pieces = []
            if va * vb < 0:                                  # the diagram crosses the beam: split at zero
                t = va / (va - vb)
                m = a + (b - a) * t
                pieces = [(a, m, va, 0.0), (m, b, 0.0, vb)]
            else:
                pieces = [(a, b, va, vb)]
            for p0, p1, v0, v1 in pieces:
                s_ = 1 if (v0 + v1) >= 0 else -1
                if abs(v0) < 1e-9 and abs(v1) < 1e-9:
                    continue
                loop = [P(p0, zc), P(p1, zc), P(p1, zc + sign * v1 * scale), P(p0, zc + sign * v0 * scale)]
                loop = [q for k, q in enumerate(loop) if k == 0 or (q - loop[k - 1]).length() > 1e-6]
                if len(loop) >= 3:
                    try:
                        meshes[s_].add_face(loop)
                    except Exception:                        # noqa: BLE001 - a sliver
                        pass
        for s_, mesh in meshes.items():
            if not mesh.faces:
                continue
            g = Group(mesh, name=f"แผนภาพ{what} {case} · {r['name']}")
            g.material = {"color": POS if s_ > 0 else NEG}
            groups.append(B._tag(g, PART, "diagram_" + kind, r["mark"],
                                 [("ชนิด", f"แผนภาพ{what}"), ("กรณีน้ำหนัก", case), ("คาน", r["name"]),
                                  ("สูงสุด", f"{max(vs):,.0f} {unit}"), ("ต่ำสุด", f"{min(vs):,.0f} {unit}")],
                                 key=r["name"]))
        if labels and peak > 1e-9:
            for v in {max(vs), min(vs)}:
                if abs(v) < 0.12 * peak:
                    continue
                i = vs.index(v)
                off = sign * v * scale
                z = zc + off + (0.04 if off >= 0 else -0.17)
                q = P(xs[i] - 0.25, z)
                m = _text_mesh(_num(v, kind), (q.x(), q.y(), q.z()), along, (0.0, 0.0, 1.0))
                if m.faces:
                    g = Group(m, name=f"ค่า{what} {v:,.0f} {unit} · {r['name']}")
                    g.material = {"color": TEXT}
                    groups.append(B._tag(g, PART, "diagram_label", r["mark"], [("ค่า", f"{v:,.0f} {unit}")],
                                         key=r["name"]))
    B.lift_groups(groups, B.floor_lift(B.settings_of(data)))
    return groups, {"runs": len(rs), "max": extremes(rs)[0], "min": extremes(rs)[1], "scale": scale,
                    "unit": unit, "what": what, "case": case}


def status_text(info) -> str:
    """One line for the panel's status bar."""
    if not info.get("runs"):
        return "ไม่มีคานที่มีผลคำนวณให้วาดแผนภาพ"
    (hi, hn), (lo, ln) = info["max"], info["min"]
    return (f"แผนภาพ{info['what']} — {info['case']} · {info['runs']} แนวคาน · "
            f"บวกสูงสุด {hi:,.0f} {info['unit']} ({hn}) · ลบสูงสุด {lo:,.0f} {info['unit']} ({ln}) · "
            "แดง = บวก (โมเมนต์: ท้องคานรับแรงดึง วาดใต้คาน) · น้ำเงิน = ลบ (โมเมนต์: บนคานรับแรงดึง วาดเหนือคาน)"
            + (" · ปลายคานติดเสา รายการคำนวณใช้ M− ไม่น้อยกว่า wL²/16 เพิ่มจากแผนภาพ" if info["what"] == "โมเมนต์ดัด"
               else ""))
