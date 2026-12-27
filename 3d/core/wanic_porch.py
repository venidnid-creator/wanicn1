# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ห้องหน้าบ้าน / ระเบียง (owner, 30 Nov): a porch has no wall on its open sides (the walls
module already leaves ``B.OPEN_OUT_WORDS`` rooms open on the outside); here it gets

- the entry steps from the ground up to the floor on the ground floor — as many risers as the
  floor's height above the ground needs at ≤ ``RISER_MAX`` (the number worked out, never typed),
  treads ``GOING`` deep, ``STEP_W`` wide (less on a short edge), at the middle of the front
  edge (the y0 side, the street side of the site plan), else of its longest open edge;
- a handrail on both sides of the steps and a guard rail (``RAIL_H`` 0.90 m, balusters
  ``BALUSTER_SP``) round every open edge, the steps' opening left free, the balusters
  ``INSET`` in from the slab edge.

Pure: the 3-D, the BOQ and the plan read the same lines (``porch_of``).
"""
from __future__ import annotations

import math

PORCH_WORDS = ("หน้าบ้าน", "ระเบียง", "ชานบ้าน", "ดาดฟ้า")
RISER_MAX = 0.175
GOING = 0.30
STEP_W = 1.50
RAIL_H = 0.90
BALUSTER_SP = 0.12
INSET = 0.10
POST = 0.05                     # 2"×2" posts at the ends and every ~1.5 m
TUBE = 0.025                    # 1"×1" balusters


def is_porch(room) -> bool:
    name = str((room or {}).get("name") or "")
    # ชาน (owner 18 Dec image 454 «ถ้าเป็นอาคารลักษณะนี้ให้มีบันไดขึ้นด้วยครับ ทุกหลัง»): the open deck of a house
    # on posts is a porch too — not a stair's landing (ชานพัก)
    return any(w in name for w in PORCH_WORDS) or (name.strip().startswith("ชาน") and "ชานพัก" not in name)


def _open_parts(rm, rooms):
    """The open stretches of the room's 4 edges: [((x, y), (x, y), (nx, ny))] with the outward
    normal — what no other room on the floor shares."""
    x0, y0 = float(rm["x"]), float(rm["y"])
    x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
    edges = [((x0, y0), (x1, y0), (0.0, -1.0)), ((x1, y0), (x1, y1), (1.0, 0.0)),
             ((x1, y1), (x0, y1), (0.0, 1.0)), ((x0, y1), (x0, y0), (-1.0, 0.0))]
    out = []
    for a, b, n in edges:
        horiz = abs(a[1] - b[1]) < 1e-9
        lo, hi = sorted((a[0], b[0]) if horiz else (a[1], b[1]))
        c = a[1] if horiz else a[0]
        cover = []
        for o in rooms:
            if o is rm:
                continue
            ox0, oy0 = float(o["x"]), float(o["y"])
            ox1, oy1 = ox0 + float(o["w"]), oy0 + float(o["d"])
            if horiz and (abs(oy0 - c) < 0.02 or abs(oy1 - c) < 0.02):
                cover.append((max(lo, ox0), min(hi, ox1)))
            if not horiz and (abs(ox0 - c) < 0.02 or abs(ox1 - c) < 0.02):
                cover.append((max(lo, oy0), min(hi, oy1)))
        u = lo
        for c0, c1 in sorted(cv for cv in cover if cv[1] - cv[0] > 0.02):
            if c0 > u + 0.05:
                out.append(((u, c), (c0, c), n) if horiz else ((c, u), (c, c0), n))
            u = max(u, c1)
        if hi > u + 0.05:
            out.append(((u, c), (hi, c), n) if horiz else ((c, u), (c, hi), n))
    return out


#: the new sets of 27 Dec, as their pictures: a low porch open with wood-look steps, no railings
OPEN_KITS = ("GW", "MW", "SW")


def open_set(s) -> bool:
    """A ready-made set (locked) or a kit of OPEN_KITS: its low ground-floor porch open, wood-look steps."""
    return bool((s.get("house_set") and s.get("set_lock") is not False) or
                str(s.get("facade_kit") or "") in OPEN_KITS)


def porch_of(data) -> list:
    """[{"floor", "room", "open": [(a, b, n)], "steps": {…} | None, "rails": [(a, b)], "posts": [(x, y)]}]
    — every porch of the building. ``steps``: {"n" risers, "R", "g", "w", "edge" (a, b, n), "mid",
    "treads": [((x, y), (x, y), z)] the nosing lines, "rails": [((x, y, z), (x, y, z))]}."""
    from core import wanic_building as B
    E = B.elements(data)
    s = E["settings"]
    lift = B.floor_lift(s)
    out = []
    for k, f in enumerate(E["floors"]):
        rooms = f.get("rooms") or []
        for rm in rooms:
            if not is_porch(rm):
                continue
            parts = _open_parts(rm, rooms)
            if not parts:
                continue
            steps = None
            if k == 0 and lift > 0.05:
                front = [p for p in parts if p[2] == (0.0, -1.0)]
                edge = max(front or parts, key=lambda p: math.dist(p[0], p[1]))
                L = math.dist(edge[0], edge[1])
                n = max(int(math.ceil(lift / RISER_MAX - 1e-9)), 1)
                w = min(STEP_W, max(L - 0.40, 0.90))
                if open_set(s):
                    w = max(L - 0.10, 0.90)          # the references: wood steps the porch's whole width
                mid = ((edge[0][0] + edge[1][0]) / 2, (edge[0][1] + edge[1][1]) / 2)
                steps = {"n": n, "R": lift / n, "g": GOING, "w": w, "edge": edge, "mid": mid,
                         "run": (n - 1) * GOING}
            rails = []
            # a set as its references: its low porch on the ground floor open, no guard rail — never upstairs
            # (owner 20 Dec «คุณต้องตรวจสอบทุกหลัง เรืองราวกันตก เพื่อความปลอดภัย»)
            set_ = bool(k == 0 and open_set(s) and lift <= 0.75)
            for a, b, nrm in ([] if set_ else parts):
                horiz = abs(a[1] - b[1]) < 1e-9
                ins = (a[0] - nrm[0] * INSET, a[1] - nrm[1] * INSET), (b[0] - nrm[0] * INSET, b[1] - nrm[1] * INSET)
                pieces = [ins]
                if steps and (a, b, nrm) == steps["edge"]:
                    cu = steps["mid"][0] if horiz else steps["mid"][1]
                    lo, hi = sorted((ins[0][0], ins[1][0]) if horiz else (ins[0][1], ins[1][1]))
                    c = ins[0][1] if horiz else ins[0][0]
                    pieces = []
                    for u0, u1 in ((lo, cu - steps["w"] / 2), (cu + steps["w"] / 2, hi)):
                        if u1 - u0 > 0.10:
                            pieces.append(((u0, c), (u1, c)) if horiz else ((c, u0), (c, u1)))
                rails += pieces
            out.append({"floor": k, "room": rm, "open": parts, "steps": steps, "rails": rails, "z": k * E["H"]})
    _one_way_down(out, lift, rows=int(s.get("row_units") or 1) > 1)
    return out


def _one_way_down(porches, lift, rows=False):
    """บันไดทางลงด้านเดียว (owner 18 Dec «ระเบียงหากกำหนดให้มีทั้งด้านหน้าและด้านหลังอาคาร ให้มีบันไดทางลงด้านเดียว»):
    a back porch has no steps when there is a front one (the street side), and of porches side by side only the
    widest keeps its steps; the guard rail of the others runs on across the edge the steps would have taken."""
    cands = [p for p in porches if p["steps"]]
    if len(cands) < 2:
        return
    drop = []
    if any(p["steps"]["edge"][2] == (0.0, -1.0) for p in cands):
        drop += [p for p in cands if p["steps"]["edge"][2] == (0.0, 1.0)]

    def touch(r1, r2):
        ax0, ay0, ax1, ay1 = r1["x"], r1["y"], r1["x"] + r1["w"], r1["y"] + r1["d"]
        bx0, by0, bx1, by1 = r2["x"], r2["y"], r2["x"] + r2["w"], r2["y"] + r2["d"]
        return ax0 <= bx1 + 0.02 and bx0 <= ax1 + 0.02 and ay0 <= by1 + 0.02 and by0 <= ay1 + 0.02

    left = [] if rows else [p for p in cands if p not in drop]     # a บ้านแถว: every unit its own steps
    for p in left:
        for q in left:
            if p is q or q in drop or p in drop or p["floor"] != q["floor"] or not touch(p["room"], q["room"]):
                continue
            Lp = math.dist(p["steps"]["edge"][0], p["steps"]["edge"][1])
            Lq = math.dist(q["steps"]["edge"][0], q["steps"]["edge"][1])
            drop.append(q if Lp >= Lq else p)
    for p in drop:
        a, b, nrm = p["steps"]["edge"]
        p["steps"] = None
        ins = ((a[0] - nrm[0] * INSET, a[1] - nrm[1] * INSET), (b[0] - nrm[0] * INSET, b[1] - nrm[1] * INSET))
        horiz = abs(a[1] - b[1]) < 1e-9
        ax = 1 if horiz else 0                       # the coordinate that is constant along the edge
        c = ins[0][ax]
        lo, hi = sorted((ins[0][1 - ax], ins[1][1 - ax]))
        p["rails"] = [r for r in p["rails"]
                      if not (abs(r[0][ax] - c) < 1e-6 and abs(r[1][ax] - c) < 1e-6
                              and lo - 1e-6 <= min(r[0][1 - ax], r[1][1 - ax]) and max(r[0][1 - ax], r[1][1 - ax]) <= hi + 1e-6)]
        if p["rails"] or lift > 0.75:                # a low ready-made set stays open, as its references
            p["rails"].append(((lo, c), (hi, c)) if horiz else ((c, lo), (c, hi)))


#: บันไดท้องเรียบ (owner 18 Dec «ผมต้องการให้ส่วนที่ขีดสีแดงออก บันไดจะมีความหนาประมาณ 12 เซนติเมตร ให้คำนวณ
#: โครงสร้างด้วย»): steps up to a raised floor are a waist slab — the treads on a sloping slab ``WAIST_T`` thick
#: (never under L/20, ACI 318 Table 7.3.1.1 simply supported), spanning from a toe beam on the ground to the
#: floor's edge beam, open underneath; low steps (≤ ``WAIST_FROM``) stay a solid block on the ground
WAIST_FROM = 0.90
WAIST_T = 0.12
TOE = (0.30, 0.30)                       # คานรับเชิงบันได b × h under the foot of the slab
#: a long flight rests on a beam across it on two posts (คานรับกลางช่วงบันได) so the waist stays WAIST_T: each
#: span one end continuous, L/24 (ACI 318 Table 7.3.1.1)
MID_BEAM, MID_POST, MID_PAD = (0.20, 0.30), 0.20, (0.60, 0.20)
WAIST_BARS = ["DB10@0.20", "DB10@0.15", "DB12@0.20", "DB12@0.15", "DB12@0.125", "DB12@0.10", "DB16@0.15",
              "DB16@0.125", "DB16@0.10"]
WAIST_TEMP = "RB9@0.20"


def is_waist(st, lift) -> bool:
    return bool(st) and lift > WAIST_FROM + 1e-9 and st["n"] >= 4


def waist(st, lift, b_=None, s=None) -> dict:
    """The waist slab of steps ``st``: {"t", "tv" (upright), "m" slope, "span", "dead", "ll", "wu", "Mu", "Vu",
    "bar", "temp", "cap", "vc", "ratio", "notes", "profile" [(s, z)]} — the profile measured outward from the
    floor's edge (s) and down from the floor (z), the ground at −lift."""
    from core import wanic_calc as C
    from core import wanic_rc as R
    from core import wanic_stair as ST
    n, Rr, g = st["n"], st["R"], st["g"]
    m = Rr / g
    run = st["run"]
    span = run + 0.15                                      # face of the edge beam to the middle of the toe beam
    n_sp = 1
    while n_sp < 4 and span / n_sp / (20.0 if n_sp == 1 else 24.0) > WAIST_T + 1e-9:
        n_sp += 1
    Ls = span / n_sp
    t = max(WAIST_T, math.ceil(Ls / (20.0 if n_sp == 1 else 24.0) * 100 - 1e-6) / 100.0)
    supports = [span * k / n_sp for k in range(1, n_sp)]
    cos = 1.0 / math.sqrt(1 + m * m)
    tv = t / cos
    b_ = b_ or {"fc": 240.0, "method": "WSD", "concrete": 2400.0, "finish": 100.0, "fy": 4000.0}
    D_, L_ = C.factors(b_)
    conc = float(b_.get("concrete", 2400.0))
    fin = float(b_.get("finish", 100.0))
    dead = conc * (t / cos + Rr / 2) + fin * (1 + Rr / g)            # per m² of plan
    ll = ST.params(s or {}, b_)["stair_ll"] if b_.get("method") else 200.0
    wu = D_ * dead + L_ * ll
    Mu, Vu = wu * Ls ** 2 / 8.0, wu * Ls * (0.625 if n_sp > 1 else 0.5)   # 2+ spans: −wL²/8 at the support
    fc = float(b_["fc"])
    sdm = b_.get("method") == "SDM"
    pick = None
    for txt in WAIST_BARS:
        bar = R.parse_bar(txt)
        cap, d, As = ST._capacity(bar, t, b_)
        vc = (0.85 * 0.53 if sdm else 0.29) * math.sqrt(fc) * 100 * d * 100
        as_min = (0.0018 if C.fy_of(bar, b_) >= 4000 else 0.0025) * 100 * t * 100
        r = max(Mu / cap if cap else 9.9, Vu / vc if vc else 9.9)
        pick = (txt, cap, vc, r, As, as_min)
        if r <= 1.0 and As >= as_min - 1e-9:
            break
    txt, cap, vc, r, As, as_min = pick
    notes = []
    if r > 1.0:
        notes.append(f"กำลังไม่พอ {r:.2f} เท่า — เพิ่มความหนาท้องบันได")
    # the profile: riser j at s = (j−1)g, tread j at z = −jR; the soffit parallel to the inner corners, tv under
    prof = [(0.0, -Rr)]
    for j in range(1, n):
        prof += [(j * g, -j * Rr), (j * g, -(j + 1) * Rr)] if j < n - 1 else [(j * g, -j * Rr), (j * g, -lift)]
    s_g = (lift - Rr - tv) / m if m else run
    s_g = min(max(s_g, 0.0), (n - 1) * g)
    prof += [(s_g, -lift), (0.0, -Rr - tv)]
    return {"t": t, "tv": tv, "m": m, "span": Ls, "run_all": span, "n_sp": n_sp, "supports": supports, "dead": dead, "ll": ll, "wu": wu, "Mu": Mu, "Vu": Vu,
            "bar": txt, "temp": WAIST_TEMP, "cap": cap, "vc": vc, "ratio": r, "As": As, "As_min": as_min,
            "notes": notes, "profile": prof, "s_g": s_g, "sdm": sdm}


def _basis(data):
    try:
        from core import wanic_calc as C
        return C.basis(data)
    except Exception:                                 # noqa: BLE001
        return None


def _area(prof) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(prof, prof[1:] + prof[:1]))) / 2.0


def calc_members(data, b_=None) -> list:
    """The waist slab of every raised entry stair in the calculation table (group «stair»)."""
    from core import wanic_building as B
    from core import wanic_calc as C
    s = B.settings_of(data)
    lift = B.floor_lift(s)
    b_ = b_ or C.basis(data)
    D_, L_ = C.factors(b_)
    out = []
    for p in porch_of(data):
        st = p["steps"]
        if not is_waist(st, lift):
            continue
        wz = waist(st, lift, b_, s)
        lab_M, lab_V = ("φMn", "φVc") if wz["sdm"] else ("M ยอมให้", "Vc ยอมให้")
        out.append(C.Member(
            "stair", f"บันไดขึ้นบ้าน ท้องบันได คสล. หนา {wz['t'] * 100:.0f} ซม. ({st['n']} ลูกตั้ง)",
            f"Mu = {wz['Mu']:,.0f} กก.-ม./ม. · Vu = {wz['Vu']:,.0f} กก./ม. (ช่วง {wz['span']:.2f} ม. "
            + ("วางอิสระ)" if wz["n_sp"] == 1 else f"× {wz['n_sp']} ช่วง มีคานรับกลางช่วงบนเสา {len(wz['supports'])} ตัว)"),
            f"{lab_M} = {wz['cap']:,.0f} ({wz['bar']}) · {lab_V} = {wz['vc']:,.0f}",
            wz["ratio"], "; ".join(wz["notes"]) or (
                f"wu = {wz['wu']:,.0f} กก./ตร.ม. · หนา ≥ L/{20 if wz['n_sp'] == 1 else 24} = "
                f"{wz['span'] * 100 / (20 if wz['n_sp'] == 1 else 24):.1f} ซม. · เหล็กหลัก {wz['bar']} "
                f"เหล็กกันร้าว {wz['temp']}"),
            qty=wz["wu"], qty_unit="กก./ตร.ม. (คนเดินขึ้นลง/ของ)", qty_factor=L_))
        m_ = out[-1]
        m_.dl = f"{wz['dead']:,.0f} กก./ตร.ม. (ท้องบันได + ขั้น + ผิว)"
        m_.ll = f"{wz['ll']:g} กก./ตร.ม. (บันได — ไม่น้อยกว่ากฎกระทรวง 2566 ข้อ 11)"
    return out


def _step_frame(st):
    """(origin at the edge's middle, along the edge u, outward n)."""
    (a, b, n) = st["edge"]
    L = math.dist(a, b) or 1.0
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    return st["mid"], u, n


def quantities(data) -> dict:
    """{"steps": n flights, "risers", "conc" m³, "form" m², "tread_area" m², "rail" m (guard + handrails)}."""
    from core import wanic_building as B
    lift = B.floor_lift(B.settings_of(data))
    q = {"steps": 0, "risers": 0, "conc": 0.0, "form": 0.0, "tread_area": 0.0, "rail": 0.0, "rooms": 0}
    for p in porch_of(data):
        q["rooms"] += 1
        q["rail"] += sum(math.dist(a, b) for a, b in p["rails"])
        st = p["steps"]
        if not st:
            continue
        n, R, g, w = st["n"], st["R"], st["g"], st["w"]
        q["steps"] += 1
        q["risers"] += n
        if is_waist(st, lift):
            # a waist slab (owner 18 Dec): the profile across the width, its toe beam; forms under the soffit,
            # both sides and every riser
            wz = waist(st, lift, _basis(data), B.settings_of(data))
            A = _area(wz["profile"])
            q["conc"] += A * w + TOE[0] * TOE[1] * w
            soffit = math.hypot(wz["s_g"], lift - st["R"] - wz["tv"])
            q["form"] += soffit * w + 2 * A + n * w * R + 2 * TOE[1] * w
            for sk in wz["supports"]:
                hp = max(lift - st["R"] - wz["m"] * sk - wz["tv"] - MID_BEAM[1] + MID_PAD[1], 0.0)
                q["conc"] += MID_BEAM[0] * MID_BEAM[1] * w + 2 * (MID_POST ** 2 * hp + MID_PAD[0] ** 2 * MID_PAD[1])
                q["form"] += (2 * MID_BEAM[1] + MID_BEAM[0]) * w + 2 * (4 * MID_POST * hp + 4 * MID_PAD[0] * MID_PAD[1])
            q["mid_beams"] = q.get("mid_beams", 0) + len(wz["supports"])
            q["waist"] = wz["t"]
        else:
            # a solid block of steps on the ground: each tread full down to the ground
            q["conc"] += sum(w * g * (lift - j * R) for j in range(1, n))
            q["form"] += 2 * sum(g * (lift - j * R) for j in range(1, n)) + n * w * R
        q["tread_area"] += (n - 1) * w * g + n * w * R
        s_ = B.settings_of(data)
        if open_set(s_) and lift <= 0.75:
            q["wood_steps"] = True                       # a ready-made set: wood-look boards, no handrails
        else:
            q["rail"] += 2 * math.hypot(st["run"] + 0.30, lift)             # both handrails
    for k in ("conc", "form", "tread_area", "rail"):
        q[k] = round(q[k], 3)
    return q


def members(data) -> list:
    """3-D: the steps (concrete, part «structure» kind «porch_step») and the railings (black steel
    square tube, kind «porch_rail»); the ground floor at z 0, the ground at −floor_lift."""
    from core import wanic_building as B
    s = B.settings_of(data)
    lift = B.floor_lift(s)
    conc = {"color": (0.80, 0.79, 0.76)}
    if open_set(s):     # the sets' wood-look steps
        from core import wanic_minimal as MN
        conc = {"color": MN.kit_of(s)["wood"][1], "mat": "ไม้เทียมลายไม้ บนขั้น คสล."}
    steel = {"color": (0.13, 0.13, 0.14)}
    out = []
    for p in porch_of(data):
        z0 = p["z"]
        st = p["steps"]
        if st:
            (mx, my), u, nrm = _step_frame(st)
            bx = B._Boxes((mx, my), u, 0.0)
            n, R, g, w = st["n"], st["R"], st["g"], st["w"]
            # wall-local: x along the edge, y = −(outward): steps go to negative y when the outward
            # normal is +y in the box frame — the box's second axis is u rotated +90°
            sgn = 1.0 if (-u[1] * nrm[0] + u[0] * nrm[1]) > 0 else -1.0
            if is_waist(st, lift):
                wz = waist(st, lift, _basis(data), s)
                ov_ = (sgn * -u[1], sgn * u[0])              # outward from the floor's edge
                bw = B._Boxes((mx, my), ov_, 0.0)
                bw.prism(wz["profile"], -w / 2, w / 2, conc)
                foot = (n - 1) * g
                bw.box(foot - TOE[0], foot, -w / 2, w / 2, -lift - TOE[1], -lift, conc)
                for sk in wz["supports"]:                     # คานรับกลางช่วง on two posts and their pads
                    zt_ = -R - wz["m"] * sk - wz["tv"]
                    bw.box(sk - MID_BEAM[0] / 2, sk + MID_BEAM[0] / 2, -w / 2, w / 2, zt_ - MID_BEAM[1], zt_, conc)
                    for dc in (-w / 2 + MID_POST / 2 + 0.05, w / 2 - MID_POST / 2 - 0.05):
                        bw.box(sk - MID_POST / 2, sk + MID_POST / 2, dc - MID_POST / 2, dc + MID_POST / 2,
                               -lift - MID_PAD[1], zt_ - MID_BEAM[1], conc)
                        bw.box(sk - MID_PAD[0] / 2, sk + MID_PAD[0] / 2, dc - MID_PAD[0] / 2, dc + MID_PAD[0] / 2,
                               -lift - 2 * MID_PAD[1], -lift - MID_PAD[1], conc)
                g_ = bw.group(f"บันไดขึ้นบ้าน คสล. ท้องบันไดหนา {wz['t'] * 100:.0f} ซม. {n} ลูกตั้ง "
                              f"(สูงลูกละ {R * 100:.1f} ซม. ลูกนอน {g * 100:.0f} ซม.) · {wz['bar']}",
                              "structure", "porch_step", "บันไดหน้าบ้าน", "IfcStair")
            else:
                for j in range(1, n):
                    a0, a1 = sorted((sgn * (j - 1) * g, sgn * j * g))
                    bx.box(-w / 2, w / 2, a0, a1, -lift, -j * R, conc)
                g_ = bx.group(f"บันไดขึ้นหน้าบ้าน คสล. {n} ลูกตั้ง (สูงลูกละ {R * 100:.1f} ซม. ลูกนอน {g * 100:.0f} ซม.)",
                              "structure", "porch_step", "บันไดหน้าบ้าน", "IfcStair")
            if g_ is not None:
                out.append(g_)
            # handrails both sides of the steps: post at the bottom and at the top, a sloped rail — none on a
            # locked ready-made set (low, wide steps, as its references)
            if open_set(s) and lift <= 0.75:
                continue
            hb = B._Boxes((mx, my), u, 0.0)
            run = st["run"]
            for side in (-1, 1):
                x_ = side * (w / 2 - INSET)
                for d_, zb in ((0.0, 0.0), (sgn * (run + 0.15), -lift)):
                    hb.box(x_ - POST / 2, x_ + POST / 2, d_ - POST / 2, d_ + POST / 2, zb, zb + RAIL_H, steel)
                # ราวบันไดเหล็กแบบราวระเบียง (owner 18 Dec «ปรับเป็นราวเหล็กตามเลข 2»): balusters every BALUSTER_SP
                # from the tread up to the sloped top rail, not one a tread (no gap a child goes through)
                span_ = run + 0.15
                dd = BALUSTER_SP
                while dd < span_ - 0.04:
                    j_ = min(max(int(math.ceil(dd / g - 1e-9)), 1), n - 1) if dd < (n - 1) * g else n
                    zb = -j_ * R if j_ < n else -lift
                    zr = RAIL_H - lift * dd / span_ - 0.03
                    if zr - zb > 0.10:
                        d_ = sgn * dd
                        hb.box(x_ - TUBE / 2, x_ + TUBE / 2, d_ - TUBE / 2, d_ + TUBE / 2, zb, zr, steel)
                    dd += BALUSTER_SP
                # the top rail: one straight 2"×2" tube down the slope, post to post
                nv = (-u[1], u[0])

                def W(xx, dd, zz):
                    return (mx + u[0] * xx + nv[0] * dd, my + u[1] * xx + nv[1] * dd, zz)
                top = B._member("structure", "porch_rail", "ราวจับ", "rect", dict(b=50.0, h=50.0),
                                [W(x_, 0.0, RAIL_H), W(x_, sgn * (run + 0.15), -lift + RAIL_H)], anchor="tc",
                                ifc="IfcRailing", name='ราวจับบันไดหน้าบ้าน เหล็กกล่องดำ 2"x2"')
                if top is not None:
                    out.append(top)
            g_ = hb.group(f"ราวจับบันไดหน้าบ้าน เหล็กกล่องดำ 2 ข้าง สูง {RAIL_H:.2f} ม.", "structure", "porch_rail",
                          "ราวบันไดหน้าบ้าน", "IfcRailing")
            if g_ is not None:
                out.append(g_)
        # the guard rail round the open edges
        for a, b in p["rails"]:
            L = math.dist(a, b)
            if L < 0.1:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            rb = B._Boxes(a, u, z0)
            rb.box(0.0, L, -0.025, 0.025, RAIL_H - 0.05, RAIL_H, steel)            # the top rail 2"×2"
            rb.box(0.0, L, -0.0125, 0.0125, 0.10, 0.125, steel)                    # the bottom rail
            m = max(1, int(math.ceil(L / 1.5)))
            for i in range(m + 1):
                t = L * i / m
                rb.box(t - POST / 2, t + POST / 2, -POST / 2, POST / 2, 0.0, RAIL_H, steel)
            t = BALUSTER_SP / 2
            while t < L - 0.03:
                rb.box(t - TUBE / 2, t + TUBE / 2, -TUBE / 2, TUBE / 2, 0.125, RAIL_H - 0.05, steel)
                t += BALUSTER_SP
            g_ = rb.group(f"ราวกันตกหน้าบ้าน เหล็กกล่องดำ ยาว {L:.2f} ม. สูง {RAIL_H:.2f} ม.", "structure",
                          "porch_rail", "ราวกันตกหน้าบ้าน", "IfcRailing")
            if g_ is not None:
                out.append(g_)
    return out


#: the steps' bars (owner, 2 Dec «บันไดให้มีเหล็กเสริมตามหลักวิศวกรรม»): a mat in every tread, 5 cm under it
STEP_BARS = "RB9@0.20"
#: เหล็กพับตามขั้น (owner, 2 Dec «บันไดชุดนี้ยังไม่พบเหล็กเสริม ทำให้มีเหล็กเสริมตามมาตรฐาน»): the main bars bent
#: along every riser and tread, anchored into the porch slab; the distribution bars along the steps
STEP_MAIN = "DB10@0.20"
STEP_ANCHOR = 0.40                       # m into the porch slab (≥ 40 d of DB10)


def bar_pieces(data) -> list:
    """The porch steps' bars, the standard detail of a stepped concrete flight: main bars ``STEP_MAIN``
    bent to the profile 5 cm inside every riser and tread, from ``STEP_ANCHOR`` into the porch slab down
    to the ground; distribution bars ``STEP_BARS`` along the width at every nosing and mid-tread, inside
    the main bars — [{"label", "bar", "shape", "length", "count", "paths"}], the ground floor at z 0 as
    :func:`members`. The 3-D, the BOQ and the cutting list read these."""
    from core import wanic_rc as R
    main = R.parse_bar(STEP_MAIN)
    dist = R.parse_bar(STEP_BARS)
    out = []
    for p in porch_of(data):
        st = p["steps"]
        if not st:
            continue
        (mx, my), u, nrm = _step_frame(st)
        sgn = 1.0 if (-u[1] * nrm[0] + u[0] * nrm[1]) > 0 else -1.0
        nv = (-u[1], u[0])
        n, R_, g, w = st["n"], st["R"], st["g"], st["w"]

        def W(xx, dd, zz):
            dd *= sgn
            return (mx + u[0] * xx + nv[0] * dd, my + u[1] * xx + nv[1] * dd, zz)
        c = 0.05
        lift_ = n * R_
        if is_waist(st, lift_):
            wz = waist(st, lift_, _basis(data), None)
            mb = R.parse_bar(wz["bar"])
            tb = R.parse_bar(wz["temp"])
            cv = 0.025 + mb.d / 2000.0
            up_ = cv / math.cos(math.atan(wz["m"]))
            z_top = -R_ - wz["tv"] + up_                       # the main bars' line at s = 0
            s_end = wz["s_g"] + 0.20
            prof_w = [(-STEP_ANCHOR, z_top), (0.0, z_top), (s_end, z_top - wz["m"] * s_end)]
            k = R.mesh_count(w, mb.s, c)
            mains = [[W(-w / 2 + c + (w - 2 * c) * i / max(k - 1, 1), dd, zz) for dd, zz in prof_w] for i in range(k)]
            L_main = sum(math.dist(a, b) for a, b in zip(prof_w, prof_w[1:]))
            along = []
            sl = math.hypot(s_end, wz["m"] * s_end)
            m_ = max(int(sl / tb.s), 1)
            dzb = (mb.d + tb.d) / 2000.0
            for i in range(m_ + 1):
                dd = s_end * i / m_
                along.append([W(-w / 2 + c, dd, z_top - wz["m"] * dd + dzb), W(w / 2 - c, dd, z_top - wz["m"] * dd + dzb)])
            out.append({"label": f"เหล็กหลักท้องบันได {wz['bar']}", "bar": mb, "shape": "ตรงตามลาด งอเข้าคานบน",
                        "length": L_main, "count": len(mains), "paths": mains})
            out.append({"label": f"เหล็กกันร้าวท้องบันได {wz['temp'].split('@')[0]}", "bar": tb, "shape": "ตรง",
                        "length": w - 2 * c, "count": len(along), "paths": along})
            continue
        # the profile inside the concrete: riser j at dd = (j-1) g (top z_{j-1}), tread j at z_j = -j R
        prof = [(-STEP_ANCHOR, -c)]
        for j in range(1, n):
            prof += [((j - 1) * g - c, -(j - 1) * R_ - c), ((j - 1) * g - c, -j * R_ - c)]
        prof += [((n - 1) * g - c, -(n - 1) * R_ - c), ((n - 1) * g - c, -n * R_ + c)]
        k = R.mesh_count(w, main.s, c)
        mains = []
        for i in range(k):
            xx = -w / 2 + c + (w - 2 * c) * i / max(k - 1, 1)
            mains.append([W(xx, dd, zz) for dd, zz in prof])
        L_main = sum(math.dist(a, b) for a, b in zip(prof, prof[1:]))
        along = []
        dz = (main.d + dist.d) / 2000.0
        for j in range(1, n + 1):                              # at every nosing, inside the bend
            along.append([W(-w / 2 + c, (j - 1) * g - c - dz, -(j - 1) * R_ - c - dz),
                          W(w / 2 - c, (j - 1) * g - c - dz, -(j - 1) * R_ - c - dz)])
            if j < n:                                          # and mid-tread
                along.append([W(-w / 2 + c, (j - 0.5) * g, -j * R_ - c - dz),
                              W(w / 2 - c, (j - 0.5) * g, -j * R_ - c - dz)])
        out.append({"label": f"เหล็กพับตามขั้น {STEP_MAIN}", "bar": main, "shape": "พับตามลูกตั้ง-ลูกนอน",
                    "length": L_main, "count": len(mains), "paths": mains})
        out.append({"label": f"เหล็กตามแนวขั้น {STEP_BARS.split('@')[0]} (จมูกบันไดและกลางลูกนอน)", "bar": dist,
                    "shape": "ตรง", "length": w - 2 * c, "count": len(along), "paths": along})
    return out
