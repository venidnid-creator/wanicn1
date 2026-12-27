"""ส่งออกโครงอาคารเป็นไฟล์ STAAD.Pro (.std) — owner 10 Dec («DEFINE_LOAD.txt», «Calculation_Rev_0»).

The building's frame as the calculation sees it (:func:`wanic_building.elements`): the stumps
(ตอม่อ, fixed at the footing's top), the columns and every beam — ground beams, floor beams, roof
beams — split at the joints along them, each a prismatic RC member (YD the depth, ZD the width).
STAAD's Y is up: the plan's x → X, the plan's y → Z.

Load cases, as the owner's file numbers them:

1 DL — SELFWEIGHT Y −1 plus each beam's own dead load less its weight (slabs, walls, finishes:
  the calculation's spans, wd / Ud / Pd); 2 LL — the live load (wl / Ul / Pl);
3–6 SEISMIC ±X ±Z — the equivalent static forces of :mod:`wanic_lateral` per level, shared by the
  joints of that level (none when the building is outside the seismic areas);
7–10 WL ±X ±Z — the wind forces per level the same way.

Combinations — กฎกระทรวง 2566 ข้อ 6 (หน่วยแรงที่ยอมให้, 101–125) and ข้อ 7 (กำลัง, 201–222), the
seismic ones 100 % one way + 30 % the other (owner's DEFINE LOAD, verbatim numbers).
Units: METER KG.
"""
from __future__ import annotations

import math

#: (number, title, [(case, factor), …]) — the owner's DEFINE LOAD, case by case
COMBOS = (
    (101, "1.0DL + 1.0LL", ((1, 1.0), (2, 1.0))),
    (102, "0.6DL + 1.0WL(+X)", ((1, 0.6), (7, 1.0))),
    (103, "0.6DL + 1.0WL(-X)", ((1, 0.6), (8, 1.0))),
    (104, "0.6DL + 1.0WL(+Z)", ((1, 0.6), (9, 1.0))),
    (105, "0.6DL + 1.0WL(-Z)", ((1, 0.6), (10, 1.0))),
    (106, "1.0DL + 0.75LL + 0.75WL(+X)", ((1, 1.0), (2, 0.75), (7, 0.75))),
    (107, "1.0DL + 0.75LL + 0.75WL(-X)", ((1, 1.0), (2, 0.75), (8, 0.75))),
    (108, "1.0DL + 0.75LL + 0.75WL(+Z)", ((1, 1.0), (2, 0.75), (9, 0.75))),
    (109, "1.0DL + 0.75LL + 0.75WL(-Z)", ((1, 1.0), (2, 0.75), (10, 0.75))),
    # 110–113 (D + 0.75L + 0.75E) removed (review 27 Dec): the allowable-stress seismic case is D + 0.75L + 0.75(0.7E)
    # = 0.525E (ASCE 7 2.4, as 118–121) — 0.75E without the 0.7 overstated E and mixed two ways of reckoning it
    (114, "1.0DL+0.7S(+X)+0.21S(+Z)", ((1, 1.0), (3, 0.7), (5, 0.21))),
    (115, "1.0DL+0.7S(-X)+0.21S(-Z)", ((1, 1.0), (4, 0.7), (6, 0.21))),
    (116, "1.0DL+0.7S(+Z)+0.21S(+X)", ((1, 1.0), (5, 0.7), (3, 0.21))),
    (117, "1.0DL+0.7S(-Z)+0.21S(-X)", ((1, 1.0), (6, 0.7), (4, 0.21))),
    (118, "1.0DL+0.75LL+0.525S(+X)+0.1575S(+Z)", ((1, 1.0), (2, 0.75), (3, 0.525), (5, 0.1575))),
    (119, "1.0DL+0.75LL+0.525S(-X)+0.1575S(-Z)", ((1, 1.0), (2, 0.75), (4, 0.525), (6, 0.1575))),
    (120, "1.0DL+0.75LL+0.525S(+Z)+0.1575S(+X)", ((1, 1.0), (2, 0.75), (5, 0.525), (3, 0.1575))),
    (121, "1.0DL+0.75LL+0.525S(-Z)+0.1575S(-X)", ((1, 1.0), (2, 0.75), (6, 0.525), (4, 0.1575))),
    (122, "0.6DL+0.7S(+X)+0.21S(+Z)", ((1, 0.6), (3, 0.7), (5, 0.21))),
    (123, "0.6DL+0.7S(-X)+0.21S(-Z)", ((1, 0.6), (4, 0.7), (6, 0.21))),
    (124, "0.6DL+0.7S(+Z)+0.21S(+X)", ((1, 0.6), (5, 0.7), (3, 0.21))),
    (125, "0.6DL+0.7S(-Z)+0.21S(-X)", ((1, 0.6), (6, 0.7), (4, 0.21))),
    (201, "1.4DL", ((1, 1.4),)),
    (202, "1.4DL + 1.7LL", ((1, 1.4), (2, 1.7))),
    (203, "1.05DL + 1.275LL + 1.6WL(+X)", ((1, 1.05), (2, 1.275), (7, 1.6))),
    (204, "1.05DL + 1.275LL + 1.6WL(-X)", ((1, 1.05), (2, 1.275), (8, 1.6))),
    (205, "1.05DL + 1.275LL + 1.6WL(+Z)", ((1, 1.05), (2, 1.275), (9, 1.6))),
    (206, "1.05DL + 1.275LL + 1.6WL(-Z)", ((1, 1.05), (2, 1.275), (10, 1.6))),
    (207, "1.2DL + 1.0LL + 1.6WL(+X)", ((1, 1.2), (2, 1.0), (7, 1.6))),
    (208, "1.2DL + 1.0LL + 1.6WL(-X)", ((1, 1.2), (2, 1.0), (8, 1.6))),
    (209, "1.2DL + 1.0LL + 1.6WL(+Z)", ((1, 1.2), (2, 1.0), (9, 1.6))),
    (210, "1.2DL + 1.0LL + 1.6WL(-Z)", ((1, 1.2), (2, 1.0), (10, 1.6))),
    (211, "0.9DL + 1.6WL(+X)", ((1, 0.9), (7, 1.6))),
    (212, "0.9DL + 1.6WL(-X)", ((1, 0.9), (8, 1.6))),
    (213, "0.9DL + 1.6WL(+Z)", ((1, 0.9), (9, 1.6))),
    (214, "0.9DL + 1.6WL(-Z)", ((1, 0.9), (10, 1.6))),
    (215, "1.05DL+1.275LL+1.0S(+X)+0.3S(+Z)", ((1, 1.05), (2, 1.275), (3, 1.0), (5, 0.3))),
    (216, "1.05DL+1.275LL+1.0S(-X)+0.3S(-Z)", ((1, 1.05), (2, 1.275), (4, 1.0), (6, 0.3))),
    (217, "1.05DL+1.275LL+1.0S(+Z)+0.3S(+X)", ((1, 1.05), (2, 1.275), (5, 1.0), (3, 0.3))),
    (218, "1.05DL+1.275LL+1.0S(-Z)+0.3S(-X)", ((1, 1.05), (2, 1.275), (6, 1.0), (4, 0.3))),
    (219, "0.9DL+1.0S(+X)+0.3S(+Z)", ((1, 0.9), (3, 1.0), (5, 0.3))),
    (220, "0.9DL+1.0S(-X)+0.3S(-Z)", ((1, 0.9), (4, 1.0), (6, 0.3))),
    (221, "0.9DL+1.0S(+Z)+0.3S(+X)", ((1, 0.9), (5, 1.0), (3, 0.3))),
    (222, "0.9DL+1.0S(-Z)+0.3S(-X)", ((1, 0.9), (6, 1.0), (4, 0.3))),
)

TOL = 1e-3


def _k(v):
    return round(float(v), 3)


def model(data) -> dict:
    """Joints, members (with their kind, mark, b, h, plan line) of the building's RC frame."""
    from core import wanic_building as B
    E = B.elements(data or {})
    lib = E["lib"]
    joints, jidx = [], {}

    def J(x, y, z):
        k = (_k(x), _k(y), _k(z))
        if k not in jidx:
            jidx[k] = len(joints) + 1
            joints.append(k)
        return jidx[k]
    sticks = []                                           # (kind, mark, (x, y, z0), (x, y, z1))
    for s in E["stumps"]:
        sticks.append(("stump", s["mark"], (s["x"], s["y"], s["z0"]), (s["x"], s["y"], s["z1"])))
    for c in E["columns"]:
        sticks.append(("column", c["mark"], (c["x"], c["y"], c["z0"]), (c["x"], c["y"], c["z1"])))
    for b in E["beams"]:
        z = float(b.get("z", 0.0))
        sticks.append(("beam", b["mark"], (b["p0"][0], b["p0"][1], z), (b["p1"][0], b["p1"][1], z)))
    for _kind, _m, a, b in sticks:
        J(*a)
        J(*b)
    members = []
    for kind, mark, a, b in sticks:
        # every joint lying on the stick splits it (a beam over its columns, a column at its beams)
        on = []
        ax = [b[i] - a[i] for i in range(3)]
        L2 = sum(v * v for v in ax)
        if L2 < 1e-9:
            continue
        for p in joints:
            t = sum((p[i] - a[i]) * ax[i] for i in range(3)) / L2
            if TOL < t * math.sqrt(L2) < math.sqrt(L2) - TOL:
                q = [a[i] + ax[i] * t for i in range(3)]
                if sum((q[i] - p[i]) ** 2 for i in range(3)) < TOL * TOL:
                    on.append((t, p))
        pts = [(0.0, (_k(a[0]), _k(a[1]), _k(a[2])))] + sorted(on) + [(1.0, (_k(b[0]), _k(b[1]), _k(b[2])))]
        spec = lib.get(mark, {})
        bw = float(spec.get("b", 0.2) or 0.2)
        hh = float(spec.get("h", bw) or bw)
        for (t0, p0), (t1, p1) in zip(pts, pts[1:]):
            if p0 == p1:
                continue
            members.append({"id": len(members) + 1, "kind": kind, "mark": mark, "j0": jidx[p0], "j1": jidx[p1],
                            "p0": p0, "p1": p1, "b": bw, "h": hh, "t0": t0, "t1": t1})
    return {"joints": joints, "members": members, "E": E}


def _beam_loads(data, mdl) -> dict:
    """{case: [(member id, text)]} — the beams' DL (less their own weight) and LL from the calculation."""
    from core import wanic_calc as C
    res = C.analyse(data)
    conc = 2400.0
    out = {1: [], 2: []}
    beams = [m for m in mdl["members"] if m["kind"] == "beam"]
    for mem in res["members"]:
        r = mem.diagram
        if mem.group != "beam" or r is None or not hasattr(r, "axis") or not hasattr(r, "spans"):
            continue
        ax = 0 if r.axis == "x" else 1
        spec = r.spec or {}
        own = float(spec.get("b", 0.2) or 0.2) * float(spec.get("h", 0.4) or 0.4) * conc
        z = float(getattr(r, "z", 0.0))
        x0 = float(getattr(r, "lo", 0.0))
        on_line = [m for m in beams if abs(m["p0"][2] - z) < 0.01
                   and abs(m["p0"][1 - ax] - r.line) < 0.01 and abs(m["p1"][1 - ax] - r.line) < 0.01]
        for sp in r.spans:
            a_sp, b_sp = x0, x0 + sp.L
            loads = {1: [(0.0, sp.L, max(float(sp.wd) - own, 0.0))] + list(sp.Ud),
                     2: [(0.0, sp.L, float(sp.wl))] + list(sp.Ul)}
            pts = {1: list(sp.Pd), 2: list(sp.Pl)}
            for m in on_line:
                ma, mb = sorted((m["p0"][ax], m["p1"][ax]))
                lo_, hi_ = max(ma, a_sp), min(mb, b_sp)
                if hi_ - lo_ < 1e-6:
                    continue
                for case in (1, 2):
                    for (u0, u1, w) in loads[case]:
                        c0, c1 = max(a_sp + u0, lo_), min(a_sp + u1, hi_)
                        if c1 - c0 > 1e-6 and abs(w) > 1e-6:
                            full = c0 - ma < 1e-6 and mb - c1 < 1e-6
                            out[case].append((m["id"], f"UNI GY {-w:.2f}" if full else
                                              f"UNI GY {-w:.2f} {c0 - ma:.3f} {c1 - ma:.3f}"))
                    for (u, P) in pts[case]:
                        xP = a_sp + u
                        if ma - 1e-6 <= xP < mb - 1e-6 and abs(P) > 1e-6:
                            out[case].append((m["id"], f"CON GY {-P:.2f} {xP - ma:.3f}"))
            x0 = b_sp
    return out


def _level_forces(data, mdl) -> dict:
    """{case 3–10: [(joint, FX, FZ)]} — the lateral forces of each level shared by its joints."""
    from core import wanic_lateral as LT
    out = {k: [] for k in range(3, 11)}
    if not LT.wanted(data):
        return out
    try:
        lat = LT.analyse(data)
    except Exception:                                 # noqa: BLE001 -- the frame without lateral loads
        return out
    H = float(lat.get("H", 3.0) or 3.0)
    cols = [m for m in mdl["members"] if m["kind"] == "column"]
    for case, act, d_, sgn in ((3, "eq", "X", 1), (4, "eq", "X", -1), (5, "eq", "Y", 1), (6, "eq", "Y", -1),
                               (7, "wind", "X", 1), (8, "wind", "X", -1), (9, "wind", "Y", 1), (10, "wind", "Y", -1)):
        F = (lat.get(act) or {}).get(d_, {}).get("F") or []
        for lev, f in enumerate(F, start=1):
            z = lev * H
            js = sorted({m["j1"] for m in cols if abs(m["p1"][2] - z) < 0.05} |
                        {m["j0"] for m in cols if abs(m["p0"][2] - z) < 0.05})
            if not js or not f:
                continue
            share = sgn * float(f) / len(js)
            for j in js:
                out[case].append((j, share if d_ == "X" else 0.0, share if d_ == "Y" else 0.0))
    return out


def _ids(nums) -> str:
    """STAAD lists: runs written «a TO b»."""
    nums = sorted(set(nums))
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(f"{nums[i]} TO {nums[j]}" if j - i >= 2 else " ".join(str(n) for n in nums[i:j + 1]))
        i = j + 1
    return " ".join(out)


def write(data, path: str = None, title: str = "WANIC BUILDING") -> str:
    """The .std text (and the file, when ``path`` is given)."""
    from core import wanic_calc as C
    mdl = model(data)
    b_ = C.basis(data)
    fc = float(b_.get("fc", 240) or 240)
    fy = float(b_.get("fy_db", 4000) or 4000)
    Ec = 15100.0 * math.sqrt(fc) * 1e4                    # kg/m²
    L = ["STAAD SPACE", f"START JOB INFORMATION", f"JOB NAME {title}", "ENGINEER DATE", "END JOB INFORMATION",
         "INPUT WIDTH 79",
         "* โครงหลังคาเหล็ก (จันทัน แป อกไก่) คำนวณแยกในรายการคำนวณ (ASD) — แรงจากหลังคาลงคานหลังคา/เสา",
         "* อยู่ในกรณีน้ำหนัก 1 DL และ 2 LL เป็นน้ำหนักแผ่/น้ำหนักจุดบนคาน (ไม่ได้ใส่ชิ้นเหล็กหลังคาในแบบจำลองนี้)",
         "* ชุดแผ่นดินไหวแบบหน่วยแรงใช้งาน: D + 0.7E, D + 0.75L + 0.525E, 0.6D + 0.7E (ASCE 7 ข้อ 2.4)",
         "UNIT METER KG", "JOINT COORDINATES"]
    for i, (x, y, z) in enumerate(mdl["joints"], start=1):
        L.append(f"{i} {x:.3f} {z:.3f} {y:.3f};")      # STAAD Y up: plan y → Z
    L.append("MEMBER INCIDENCES")
    for m in mdl["members"]:
        L.append(f"{m['id']} {m['j0']} {m['j1']};")
    L += ["DEFINE MATERIAL START", "ISOTROPIC CONCRETE", f"E {Ec:.4E}", "POISSON 0.17", "DENSITY 2400",
          "ALPHA 1E-05", "DAMP 0.05", "END DEFINE MATERIAL", "MEMBER PROPERTY AMERICAN"]
    groups = {}
    for m in mdl["members"]:
        # a beam's depth is its h; a column's sides b × h (YD along the local y)
        groups.setdefault((round(m["h"], 3), round(m["b"], 3)), []).append(m["id"])
    for (h, bw), ids in sorted(groups.items()):
        L.append(f"{_ids(ids)} PRISMATIC YD {h:.3f} ZD {bw:.3f}")
    L += ["CONSTANTS", "MATERIAL CONCRETE ALL", "SUPPORTS"]
    zmin = min(p[2] for p in mdl["joints"]) if mdl["joints"] else 0.0
    base = [i for i, p in enumerate(mdl["joints"], start=1) if abs(p[2] - zmin) < 1e-6]
    L.append(f"{_ids(base)} FIXED")
    bl = _beam_loads(data, mdl)
    lf = _level_forces(data, mdl)
    titles = {3: "SEISMIC +X", 4: "SEISMIC -X", 5: "SEISMIC +Z", 6: "SEISMIC -Z"}
    for n, t in titles.items():
        L.append(f"LOAD {n} LOADTYPE Seismic  TITLE {t}")
        L += _joint_loads(lf[n])
        L.append("*")
    L += ["LOAD 1 LOADTYPE Dead  TITLE DL", "SELFWEIGHT Y -1"]
    L += _member_loads(bl[1])
    L += ["*", "LOAD 2 LOADTYPE Live  TITLE LL"]
    L += _member_loads(bl[2])
    L.append("*")
    for n, t in ((7, "WL(+X)"), (8, "WL(-X)"), (9, "WL(+Z)"), (10, "WL(-Z)")):
        L.append(f"LOAD {n} LOADTYPE Wind  TITLE {t}")
        L += _joint_loads(lf[n])
        L.append("*")
    L.append("*" * 51)
    for num, t, parts in COMBOS:
        if num == 201:
            L.append("*" * 51)
        L += [f"LOAD {num} {t}", "REPEAT LOAD", " ".join(f"{c} {f:g}" for c, f in parts) + " ", "*"]
    L += ["*" * 51, "PERFORM ANALYSIS", "LOAD LIST 201 TO 222", "START CONCRETE DESIGN", "CODE ACI 2005",
          f"FC {fc * 1e4:.0f} ALL", f"FYMAIN {fy * 1e4:.0f} ALL", f"FYSEC {2400 * 1e4:.0f} ALL",
          "CLB 0.03 ALL", "CLT 0.03 ALL", "CLS 0.03 ALL",
          f"DESIGN BEAM {_ids([m['id'] for m in mdl['members'] if m['kind'] == 'beam'])}",
          f"DESIGN COLUMN {_ids([m['id'] for m in mdl['members'] if m['kind'] != 'beam'])}",
          "END CONCRETE DESIGN", "LOAD LIST 101 TO 125", "PRINT SUPPORT REACTION", "PRINT STORY DRIFT", "FINISH", ""]
    text = "\n".join(L)
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return text


def _member_loads(rows) -> list:
    if not rows:
        return []
    return ["MEMBER LOAD"] + [f"{mid} {t}" for mid, t in rows]


def _joint_loads(rows) -> list:
    rows = [r for r in rows if abs(r[1]) > 1e-6 or abs(r[2]) > 1e-6]
    if not rows:
        return []
    return ["JOINT LOAD"] + [f"{j} FX {fx:.2f}" if abs(fz) < 1e-9 else f"{j} FZ {fz:.2f}" for j, fx, fz in rows]
