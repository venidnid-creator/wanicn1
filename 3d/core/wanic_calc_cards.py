# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รายการคำนวณแบบการ์ด (booklet cards) — footings, slabs, the roof frame,
and the earthquake/wind moment on the beams; plus the choice to print only
the critical member of each mark.

Standards (as the basis page states):
- concrete: วสท. 011008 / ACI 318 — SDM U = 1.4D + 1.7L, φ 0.90 bending,
  0.85 shear; or WSD (ประกาศ มท. 2567) fs = 0.5 fy ≤ 1,500 · SD40 ≤ 2,000 ksc,
  fc = 0.375 fc′ (ไม่เกิน 0.45fc′ ของประกาศ มท. 2567), j = 1 − k/3 of the section;
- footings: soil pressure on the service load; bending at the column face,
  one-way shear at d from the face (Vc = 0.53 √fc′ b d), punching at d/2
  round the stump (Vc = 1.06 √fc′ b0 d) — φ 0.85 (SDM);
- slabs: ACI 318-63 Method 2 coefficients (วสท.), short and long span,
  continuous / discontinuous edges; one-way slabs wL²/10 (continuous) or
  wL²/8; As,min 0.0018 b t (SD40) / 0.0025 b t (SR24); spacing ≤ 3t, 45 cm;
- the roof: steel / timber members by allowable stress (AISC ASD, Fb =
  0.60 Fy), deflection L/180."""
from __future__ import annotations

import math

from core import wanic_calc as C
from core import wanic_rc as R

#: (negative at a continuous edge, positive, negative at a discontinuous edge)
#: for m = 1.0 … 0.5 — the same table as wanic_calc.SLAB_COEF
_MS = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5]


def coef(m: float, disc: int) -> tuple:
    rows = C.SLAB_COEF[max(0, min(4, disc))]
    m = max(0.5, min(1.0, m))
    for i in range(5):
        if _MS[i + 1] - 1e-9 <= m <= _MS[i] + 1e-9:
            f = (_MS[i] - m) / 0.1
            return tuple(a + (b - a) * f for a, b in zip(rows[i], rows[i + 1]))
    return rows[-1]


def _as_need(M, b_cm, d_cm, bar, b_, mc=False):
    """Steel (cm²) for M (kg·m) on a width b (cm); ``mc``: WSD past Mc = Rbd² needs a thicker section (inf)."""
    if M <= 0:
        return 0.0
    if b_["method"] == "SDM":
        fc, fy = b_["fc"], C.fy_of(bar, b_)
        Rn = M * 100 / (C.phi(b_, "flex") * b_cm * d_cm * d_cm)
        disc = 1 - 2 * Rn / (0.85 * fc)
        if disc <= 0:
            return float("inf")
        return 0.85 * fc / fy * (1 - math.sqrt(disc)) * b_cm * d_cm
    fs = C.fs_of(bar, b_)
    if mc and M * 100 > C.wsd_mc(b_["fc"], fs, b_cm, d_cm, b_.get("qc", True)) + 1e-6:
        return float("inf")            # past Mc = Rbd² the concrete crushes first: a thicker section, not steel
    return M * 100 / (fs * C.wsd_j(b_["fc"], fs, b_.get("qc", True)) * d_cm)


def _spacing(As_per_m, bar, t):
    """The spacing (m) of ``bar`` for As (cm²/m), ≤ 3t and ≤ 0.45, down to 2.5 cm."""
    if not bar or As_per_m <= 0:
        return 0.0
    if math.isinf(As_per_m):
        return 0.001                    # no spacing holds it (WSD past Mc): the slab must be thicker
    s = bar.area / As_per_m
    s = min(s, 3 * t, 0.45)
    return math.floor(s * 40) / 40


# ---- footings ------------------------------------------------------------------------

def footing_rows(res_all, data, critical=False) -> list:
    """Per footing: dict with the card's numbers. ``critical``: the most
    loaded footing of each mark only."""
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    b_ = res_all["basis"]
    fc = b_["fc"]
    D_, L_ = C.factors(b_)
    avg = (D_ + L_) / 2.0
    loads = dict(res_all["columns"])
    stumps = {(round(s["x"], 3), round(s["y"], 3)): s["mark"] for s in E["stumps"]}
    out = []
    for f in E["footings"]:
        k = (round(f["x"], 3), round(f["y"], 3))
        sp = lib.get(f["mark"], {})
        Pu = sum(loads.get(n_, 0.0) for n_ in (f.get("nodes") or [k]))
        P = Pu / D_                                   # service: ÷ 1.4, never under D + L
        w, l, t = (float(sp.get(x, 0)) for x in ("w", "l", "t"))
        depth = float(sp.get("depth") or 1.5)
        self_w = w * l * t * b_["concrete"]
        A = w * l
        # a combined footing's centre has no stump: PC1's width, as wanic_calc.analyse takes it (owner 30 Dec: the
        # book's CF3 read 10.04 t/m² against the calculation's 9.95 — 0.20 here, 0.35 there)
        st = lib.get(stumps.get(k), {}) if stumps.get(k) else (lib.get("PC1") or {})
        c = float(st.get("b", 0.2))
        # q = (P + the footing + the backfill over it, 1.8 t/m³) / A ≤ qa (gross, owner 15 Dec «ทำ») — the
        # same formula as the calculation (wanic_calc.analyse) so the model and the book never differ
        n_st = len(f.get("nodes") or [k])
        self_w += max(A - c * c * n_st, 0.0) * max(depth - t, 0.0) * 1800.0
        q = (P + self_w) / A if A else 0.0                        # kg/m², service
        from core import wanic_pile as PL
        pb_ = PL.spec_geometry(sp, data, b_)["pile_b"] if int(sp.get("piles") or 0) else None
        fs_ = C.footing_struct(sp, Pu, c, b_, fc, pb_)
        bar, d = fs_["bar"], fs_["d"]
        Mu, As, need, nbar = fs_["Mu"], fs_["As"], fs_["need"], fs_["nbar"]
        V1, Vc1, V2, Vc2 = fs_["V1"], fs_["Vc1"], fs_["V2"], fs_["Vc2"]
        bd = fs_.get("bond") or {}
        if f.get("nodes") and (len(f["nodes"]) > 2 or sp.get("group")):
            # ฐานรากร่วมหลายเสา (24 Dec): the slab both ways (wanic_combined.group_struct, as the model)
            from core import wanic_combined as CF
            gs_ = CF.group_struct(f, sp, E, lib, loads, b_, fc)
            c = max(float(lib.get(stumps.get((round(n_[0], 3), round(n_[1], 3))), {}).get("b", 0.2))
                    for n_ in f["nodes"])
            Mu, As = gs_["Mu"], gs_["As"]
            bar = gs_["bar"] or bar
            nbar = R.mesh_count(l, bar.s) if bar and bar.s else gs_["nbar"]
            need = math.ceil(As / bar.area) if bar else 0
            V1, Vc1, V2, Vc2 = gs_["V1"], gs_["Vc1"], gs_["V2"], gs_["Vc2"]
            k = tuple(f["nodes"][0])
            bd = {}
        elif f.get("nodes"):                          # ฐานรากร่วม: the beam along the two columns
            from core import wanic_combined as CF
            (ax_, ay_), (bx_, by_) = f["nodes"]
            along_x = abs(bx_ - ax_) >= abs(by_ - ay_)
            cs = [float(lib.get(stumps.get(n_), {}).get("b", 0.2)) for n_ in f["nodes"]]
            ck = CF.check(math.dist((ax_, ay_), (bx_, by_)), math.dist((ax_, ay_), (f["x"], f["y"])),
                          w if along_x else l, l if along_x else w, t, loads.get((ax_, ay_), 0.0),
                          loads.get((bx_, by_), 0.0), cs[0], cs[1], fc)
            c = max(cs)
            Mu = max(ck["Mpos"], ck["Mneg"])
            wide = l if along_x else w
            As = max(_as_need(Mu, wide * 100, d * 100, bar, b_), 0.0018 * wide * 100 * t * 100)
            need = math.ceil(As / bar.area) if bar else 0
            nbar = R.mesh_count(wide, bar.s) if bar and bar.s else need
            V1, Vc1, V2, Vc2 = ck["V1"], ck["Vc1"], ck["V2"], ck["Vc2"]
            k = (ax_, ay_)
            bd = {}
        # the bars the other way: spread over the footing's length (review 23 Dec: CF1 0.80×2.85 showed the
        # same count both ways) — the slab cantilevering from the column across the short side
        long_, short_ = max(w, l), min(w, l)
        nbar_t, need_t = nbar, need
        if bar and long_ - short_ > 1e-6:
            qu_ = Pu / A if A else 0.0
            arm_t = max((short_ - c) / 2, 0.0)
            Mt = qu_ * long_ * arm_t * arm_t / 2
            As_t = max(_as_need(Mt, long_ * 100, d * 100, bar, b_), 0.0018 * long_ * 100 * t * 100)
            need_t = math.ceil(As_t / bar.area) if As_t != float("inf") else 999
            nbar_t = R.mesh_count(long_, bar.s) if bar.s else need_t
        piles = int(sp.get("piles") or 0)
        from core import wanic_pile as PL
        pcap = PL.cap_of(sp, data, b_)
        cap = piles * pcap * 1000 if piles else b_["soil"] * 1000 * A
        out.append({"pcap": pcap, "ptype": PL.type_of_spec(sp), "mark": f["mark"], "x": f["x"], "y": f["y"], "w": w, "l": l, "t": t, "depth": depth,
                    "P": P, "q": q, "soil": b_["soil"] * 1000, "cap": cap, "piles": piles, "stump": stumps.get(k, "-"),
                    "c": c, "Mu": Mu, "As": As, "bar": bar, "nbar": nbar, "need": need, "V1": V1, "Vc1": Vc1,
                    "nbar_t": nbar_t, "need_t": need_t,
                    "V2": V2, "Vc2": Vc2, "bond": bd, "extra": [] if f.get("nodes") else fs_.get("extra") or [], "pile_e": sp.get("pile_e"), "nodes": f.get("nodes"),
                    "ok": (P + self_w) <= cap and V1 <= Vc1 and V2 <= Vc2 and nbar >= need and nbar_t >= need_t
                    and bd.get("r", 0.0) <= 1.0 + 1e-9
                    and (f.get("nodes") or fs_.get("r_t", 0.0) <= 1.0 + 1e-9)
                    and (f.get("nodes") or fs_.get("r", 0.0) <= 1.0 + 1e-9)})
    if critical:
        best = {}
        for r in out:
            if r["mark"] not in best or r["P"] > best[r["mark"]]["P"]:
                best[r["mark"]] = r
        out = list(best.values())
    return sorted(out, key=lambda r: (r["mark"], -r["P"]))


def footing_pages(bk, res_all, data, critical=False):
    from core.wanic_calc_book import BLUE, GREEN, RED
    rows = footing_rows(res_all, data, critical)
    per = 3                                         # three a page: the notes fit their column (16 Dec)
    for start in range(0, len(rows), per):
        bk.page("ฐานราก", f"Foot-{start // per + 1}")
        low = 0.0
        for i, r in enumerate(rows[start:start + per]):
            x, y = 12 + i * 92, 38
            yy = bk.table(x, y, [20, 22, 22, 20], [("NO.", "กว้าง(ซม.)", "ยาว(ซม.)", "หนา(ซม.)"),
                                                   ((r["mark"], BLUE), (f"{r['w'] * 100:.0f}", BLUE),
                                                    (f"{r['l'] * 100:.0f}", BLUE), (f"{r['t'] * 100:.0f}", BLUE))], 7.5)
            bar = r["bar"]
            body = [("Footing", "", ("OK" if r["ok"] else "NG", GREEN if r["ok"] else RED)),
                    ("P (ใช้งาน)", "kg.", f"{r['P']:,.0f}"),
                    ("Mx / My", "kg.-m.", "0.00 / 0.00"),
                    ("แรงดันดิน q", "kg./m²", f"{r['q']:,.0f}"),
                    ("ความลึก", "m.", f"{r['depth']:.2f}"),
                    ("เสาเข็ม" if r["piles"] else "ดินรับได้", "", f"{r['piles']} ต้น" if r["piles"]
                     else f"{r['soil']:,.0f} kg/m²"),
                    ("รับน้ำหนักได้", "kg.", f"{r['cap']:,.0f}"),
                    ("ตอม่อ", "", f"{r['stump']} {r['c'] * 100:.0f}×{r['c'] * 100:.0f} ซม."),
                    ("โมเมนต์ Mu", "kg-m", f"{r['Mu']:,.2f}"),
                    ("As (ต้องการ)", "cm²", "—" if r["As"] == float("inf") else
                     f"{r['As']:.2f} ({r.get('need', 0)} เส้น)"),
                    ("เหล็กตามยาว", (f"{bar.kind}{bar.d}" if bar else "-", BLUE), (str(r["nbar"]), BLUE)),
                    ("เหล็กตามกว้าง", (f"{bar.kind}{bar.d}" if bar else "-", BLUE), (str(r.get("nbar_t", r["nbar"])), BLUE)),
                    ("เฉือนทางเดียว Vu", "kg.", f"{r['V1']:,.0f}"),
                    ("φVc ทางเดียว", "kg.", f"{r['Vc1']:,.0f}"),
                    ("เฉือนทะลุ Vu", "kg.", f"{r['V2']:,.0f}"),
                    ("φVc ทะลุ", "kg.", f"{r['Vc2']:,.0f}")]
            bd = r.get("bond") or {}
            if bd.get("ld"):
                if bd.get("u"):
                    body.append(("ยึดเหนี่ยว Σo ต้องการ/มี", "cm.", f"{bd['so_need']:.2f} / {bd['so_have']:.2f}"))
                body.append(("ระยะฝัง ld / มี", "cm.", f"{bd['ld']:.1f} / {bd['avail']:.1f}"
                             + (" +ขอ" if bd.get("hook") else "")))
            if r["piles"]:                               # the cap on piles (course, Lessons 16–17)
                body.insert(9, ("แรงต่อเข็ม P", "kg.", f"{r['P'] / max(r['piles'], 1):,.0f}"))
            yb = bk.table(x, yy + 2, [34, 18, 36], body, 6.2, left=True)
            # the notes of the cap wrapped in the card's own width — never into the next card (16 Dec)
            ln_ = [ln for tx_ in (r.get("extra") or []) for ln in bk.wrap(tx_, 88, 4.3)]
            for j_, tx_ in enumerate(ln_):
                bk.text(x, yb + 1 + j_ * 4.3, 88, 4.3, tx_, 4.3)
            yb += 1 + len(ln_) * 4.3
            bk.text(x, yb + 1, 86, 6, f"Grid ({r['x']:.2f}, {r['y']:.2f})", 5.2)
            yy = yb + 7 - 11 - len(body) * 7.0       # the box below comes at yb + 7
            shear = max(r["V1"] / r["Vc1"] if r["Vc1"] else 0.0, r["V2"] / r["Vc2"] if r["Vc2"] else 0.0)
            yp_ = bk.plain(x, yy + 11 + len(body) * 7.0, 88, [
                f"น้ำหนักที่ลงฐาน ≈ {r['P'] / 1000:,.1f} ตัน",
                ("เสาเข็ม" if r["piles"] else "ดินใต้ฐาน") + f"รับได้ ≈ {r['cap'] / 1000:,.1f} ตัน",
                f"ใช้กำลังไป {r['P'] / r['cap'] * 100 if r['cap'] else 999:,.0f} % · "
                f"แผ่นฐานรับแรงเฉือนใช้ไป {shear * 100:,.0f} %",
                (f"เหล็กตะแกรงในแบบ {r['nbar']} เส้น ต้องการ {r.get('need', 0)} เส้น" if r.get("nbar_t", r["nbar"]) == r["nbar"]
                 and r.get("need_t", r.get("need", 0)) == r.get("need", 0) else
                 f"เหล็กตะแกรง ตามยาว {r['nbar']}/{r.get('need', 0)} · ตามกว้าง {r['nbar_t']}/{r['need_t']} เส้น (มี/ต้องการ)"),
                "→ ผ่าน" if r["ok"] else ("→ ไม่ผ่าน — ลดระยะเรียงเหล็กฐานราก" if r["nbar"] < r.get("need", 0)
                                         and (r["P"] <= r["cap"]) else "→ ไม่ผ่าน — ขยายฐาน/เพิ่มเข็ม")],
                r["ok"], 5.0)
            low = max(low, yp_)
        y_f = max(low + 2, 200.0)
        bk.text(12, y_f, 262, 6, "อ้างอิง วสท. 011008 / ACI 318: แรงดันดินจากน้ำหนักใช้งาน · โมเมนต์ที่ผิวตอม่อ · φVc ทางเดียว = φ0.53√fc′bd", 5.0)
        bk.text(12, y_f + 6, 262, 6, "เฉือนทางเดียวที่ระยะ d · เฉือนทะลุที่ d/2 รอบตอม่อ φVc = φ1.06√fc′b0d (WSD 0.53√fc′b0d) · "
                "As ≥ min(14/fy·bd, 1.34As) และ ≥ 0.0018bt · ฐานเข็ม: M = ΣP·L₀, เข็มคร่อมหน้าตัด (x + b/2)/b", 5.0)
        bk.text(12, y_f + 12, 262, 6, "ยึดเหนี่ยว (WSD) u = 3.23√fc′/D ≤ 35 ksc · Σo ≥ V/(u·j·d) · ระยะฝัง ld = D·fs/4u "
                "(SDM ld = 0.06Ab·fy/√fc′ ≥ 0.0057D·fy) · ฝังไม่พอให้งอขอ 90° (+12D)", 5.0)


def footing_afes(r: dict, sp: dict, data, b_: dict) -> dict:
    """The footing worked through the way the real set's AFES sheets do (ไม้ขาว pp. 67–112, ACI 318-05):
    stability (pile reaction R = ΣFz/Np ± ΣMy·X/ΣX² ± ΣMx·Y/ΣY², or the soil), the design moment and
    shear at the stump face in X and Y, the required steel (As by analysis, 4/3·As, 14/fy·bd, 0.0018·b·t),
    one-way shear X/Y, two-way shear by ACI 11-33/34/35 and the punching round the pile heads. The same
    formulas as :func:`wanic_calc.footing_struct` (the model's pass/fail)."""
    from core import wanic_building as B
    from core import wanic_pile as PL
    fc = b_["fc"]
    D_, _L = C.factors(b_)
    sdm = b_["method"] == "SDM"
    ph = C.phi(b_, "shear") if sdm else 1.0
    w, l, t, c = r["w"], r["l"], r["t"], r["c"]
    Pu = r["P"] * D_
    n = int(r["piles"] or 0)
    pb = PL.spec_geometry(sp, data, b_)["pile_b"] if n else 0.0
    fs_ = C.footing_struct(sp, Pu, c, b_, fc, pb if n else None)
    bar, d = fs_["bar"], fs_["d"]
    Wf = w * l * t * b_["concrete"]
    # the backfill over the footing (1.8 t/m³, owner 15 Dec «ทำ»): counted in ΣFz, as wanic_calc.analyse does
    Wf += max(w * l - c * c * len(r.get("nodes") or [0]), 0.0) * max(float(r.get("depth") or 1.5) - t, 0.0) * 1800.0
    out = {"Pu": Pu, "P": r["P"], "Wf": Wf, "d": d, "bar": bar, "n": n, "pb": pb, "fs": fs_, "dirs": []}
    if n:
        pts = B.pile_points({**sp, "w": w, "l": l, "piles": n}, 0.0, 0.0)
        Fz = r["P"] + Wf
        sx2 = sum(p_[0] ** 2 for p_ in pts)
        sy2 = sum(p_[1] ** 2 for p_ in pts)
        Rm = Fz / n
        out["stab"] = {"Fz": Fz, "sx2": sx2, "sy2": sy2, "Rmax": Rm, "Rmin": Rm, "Ra": r["pcap"] * 1000,
                       "ok": Rm <= r["pcap"] * 1000 + 1e-6 and Rm >= 0}
        Pp = Pu / n

        def frac(x, crit):
            return min(max((x - crit) / max(pb, 0.05) + 0.5, 0.0), 1.0)
    else:
        q = (r["P"] + Wf) / (w * l)
        out["stab"] = {"q": q, "qa": r["soil"], "ok": q <= r["soil"] + 1e-6}
        qu = Pu / (w * l)
    vf = 0.53 if sdm else 0.29
    for ax, name in ((0, "X"), (1, "Y")):
        along, B_ = (w, l) if ax == 0 else (l, w)
        arm = (along - c) / 2
        if n:
            Mu = max(sum(Pp * (p_[ax] - c / 2) for p_ in pts if p_[ax] > c / 2 + 1e-9),
                     sum(Pp * (-p_[ax] - c / 2) for p_ in pts if -p_[ax] > c / 2 + 1e-9), 0.0)
            Vu = max(sum(Pp * frac(p_[ax], c / 2 + d) for p_ in pts),
                     sum(Pp * frac(-p_[ax], c / 2 + d) for p_ in pts))
        else:
            Mu = qu * B_ * arm * arm / 2
            Vu = qu * B_ * max(arm - d, 0.0)
        a2, a3, a4, at, As = C.mesh_need(Mu, B_, d, t, bar, b_, fc)
        nb = R.mesh_count(B_, bar.s) if bar and bar.s else 0
        have = nb * (bar.area if bar else 0.0)
        Vc = ph * vf * math.sqrt(fc) * B_ * 100 * d * 100
        out["dirs"].append({"dir": name, "B": B_, "arm": arm, "Mu": Mu, "a2": a2, "a3": a3, "a4": a4, "at": at,
                            "As": As, "nb": nb, "have": have, "ok": have >= As - 1e-6, "Vu": Vu, "Vc": Vc,
                            "v_ok": Vu <= Vc + 1e-6})
    b0, _n_in, al_ = C.crit_b0(0.0, 0.0, c + d, w, l)
    vc, eq = C.punch_vc(fc, b0, d, ph, sdm, 1.0, al_) if b0 > 0 else (0.0, (0.0, 0.0, 0.0))
    out["punch"] = {"b0": b0, "Vu": fs_["V2"], "Vc": vc, "eq": eq, "beta": 1.0, "alpha": al_,
                    "ok": fs_["V2"] <= vc + 1e-6 or (n == 1)}
    out["pile_punch"] = fs_.get("pile_punch")
    return out


def footing_afes_pages(bk, res_all, data):
    """รายละเอียดการคำนวณฐานราก one page per footing mark (its most loaded footing), set out as the AFES
    «Calculation Sheet of Foundation» of the real set: 1 ข้อมูล · 2 น้ำหนัก · 3 เสถียรภาพ · 4 โมเมนต์/เหล็กเสริม
    X–Y · 5 เฉือนทางเดียว · 6 เฉือนทะลุรอบตอม่อ · 7 เฉือนทะลุรอบหัวเข็ม."""
    from core import wanic_building as B
    from core.wanic_calc_book import BLUE, GREEN, RED
    b_ = res_all["basis"]
    lib = B.elements(data)["lib"]
    sdm = b_["method"] == "SDM"
    fc = b_["fc"]

    def res(ok):
        return ("OK", GREEN) if ok else ("NG", RED)
    for r in footing_rows(res_all, data, True):
        if r.get("nodes"):
            continue                                  # ฐานรากร่วม: its own beam check (wanic_combined)
        sp = lib.get(r["mark"], {})
        A = footing_afes(r, sp, data, b_)
        bar, d = A["bar"], A["d"]
        bk.page(f"ฐานราก {r['mark']} — รายละเอียดการคำนวณ (AFES)", f"F-{r['mark']}")
        x, y = 10, 30
        bk.text(x, y, 190, 7, "1. ข้อมูลฐานราก (FOUNDATION DATA)", 6.2, BLUE, bold=True)
        fy = C.fy_of(bar, b_)
        rows = [("ฐานราก / ตอม่อ", f"{r['mark']} / {r['stump']}"),
                ("ขนาด กว้าง × ยาว × หนา", f"{r['w']:.2f} × {r['l']:.2f} × {r['t']:.2f} ม."),
                ("ตอม่อ (Pl × Pw)", f"{r['c'] * 100:.0f} × {r['c'] * 100:.0f} ซม."),
                ("ระดับหลังฐานลึก", f"{r['depth']:.2f} ม."),
                ("คอนกรีต fc′ / เหล็ก fy", f"{fc:,.0f} / {fy:,.0f} กก./ซม.²"),
                ("ความลึกประสิทธิผล d", f"{d * 1000:,.1f} มม."),
                ("เหล็กตะแกรง", f"{bar.kind}{bar.d} @{bar.s:.3f} ม. สองทาง" if bar and bar.s else str(sp.get("bars", "-"))),
                ("วิธีออกแบบ", ("กำลัง (SDM) φ ดัด " + f"{C.phi(b_, 'flex'):.2f} เฉือน {C.phi(b_, 'shear'):.2f}")
                 if sdm else "หน่วยแรงใช้งาน (WSD)")]
        if A["n"]:
            rows.append(("เสาเข็ม", f"{r['ptype'] or 'เข็ม'} {A['pb'] * 100:.0f} ซม. × {A['n']} ต้น · "
                                    f"Ra {r['pcap']:.1f} ตัน/ต้น"))
        else:
            rows.append(("ดินรับน้ำหนักปลอดภัย qa", f"{r['soil']:,.0f} กก./ม.²"))
        yy = bk.table(x, y + 8, [70, 118], rows, 6.6, left=True)
        bk.text(x, yy + 3, 190, 7, "2. น้ำหนักและชุดน้ำหนัก (LOAD COMBINATION)", 6.2, BLUE, bold=True)
        yy = bk.table(x, yy + 11, [22, 96, 70], [
            ("Comb.", "ชุดน้ำหนัก", "ΣFz (กก.)"),
            ("101", "1.0DL + 1.0LL (ตรวจเสถียรภาพ) + น้ำหนักฐาน + ดินถม", f"{A['P'] + A['Wf']:,.0f}"),
            ("201", ("1.4DL + 1.7LL (ออกแบบเหล็กเสริม) กฎกระทรวง 2566 ข้อ 7" if sdm else
                     "1.0DL + 1.0LL (WSD)"), f"{A['Pu']:,.0f}")], 6.6, left=True)
        bk.text(x, yy + 3, 190, 7, "3. ตรวจเสถียรภาพ (CHECK OF STABILITY)", 6.2, BLUE, bold=True)
        st = A["stab"]
        if A["n"]:
            bk.text(x, yy + 10, 188, 5, "R = ΣFz/Np ± ΣMy·X/ΣXi² ± ΣMx·Y/ΣYi² · Ru = Rmax ≤ Ra", 4.8)
            bk.text(x, yy + 15.5, 188, 5, "Uf = min(0, Rmin) ≥ 0 ไม่มีแรงถอน · Mx = My = 0 (แรงด้านข้าง: หมวด 7)", 4.8)
            yy = bk.table(x, yy + 21, [16, 26, 26, 30, 30, 30, 30], [
                ("Np", "ΣXi² ม.²", "ΣYi² ม.²", "Rmax กก.", "Rmin กก.", "Ra กก.", "ผล"),
                (str(A["n"]), f"{st['sx2']:.3f}", f"{st['sy2']:.3f}", f"{st['Rmax']:,.0f}", f"{st['Rmin']:,.0f}",
                 f"{st['Ra']:,.0f}", res(st["ok"]))], 6.6)
        else:
            bk.text(x, yy + 10, 190, 6, "q = (P + Wฐาน + Wดินถม 1.8 ตัน/ลบ.ม.)/A ≤ qa (น้ำหนักใช้งาน · qa แบบรวม)", 4.8)
            yy = bk.table(x, yy + 17, [40, 40, 40, 40, 28], [
                ("ΣFz กก.", "A ม.²", "q กก./ม.²", "qa กก./ม.²", "ผล"),
                (f"{A['P'] + A['Wf']:,.0f}", f"{r['w'] * r['l']:.2f}", f"{st['q']:,.0f}", f"{st['qa']:,.0f}",
                 res(st["ok"]))], 6.6)
        # right column
        x, y = 206, 30
        bk.text(x, y, 190, 7, "4. โมเมนต์ออกแบบและเหล็กเสริม (REQUIRED REINFORCEMENT)", 6.0, BLUE,
                bold=True)
        bk.text(x, y + 7.5, 188, 5, "โมเมนต์ที่ผิวตอม่อ · As2 = ρ·b·d (วิเคราะห์) · As3 = 1.333·As2 · As4 = 14/fy·b·d (ACI 10.5.3)", 4.6)
        bk.text(x, y + 12.8, 188, 5, "Ast = 0.0018·b·t (ACI 7.12.2) · As ต้องการ = max(As2, Ast, min(As3, As4))", 4.6)
        rws = [("ทิศ", "b ม.", "Mu กก.-ม.", "As2", "As3", "As4", "Ast", "As ต้อง", "ใช้", "As มี", "ผล")]
        for dd in A["dirs"]:
            fmt = (lambda v: "—" if not math.isfinite(v) else f"{v:.2f}")
            rws.append((dd["dir"], f"{dd['B']:.2f}", f"{dd['Mu']:,.0f}", fmt(dd["a2"]), fmt(dd["a3"]), fmt(dd["a4"]),
                        fmt(dd["at"]), fmt(dd["As"]), f"{dd['nb']}-{bar.kind}{bar.d}" if bar else "-",
                        f"{dd['have']:.2f}", res(dd["ok"])))
        yy = bk.table(x, y + 19, [10, 14, 22, 16, 16, 16, 16, 18, 24, 16, 14], rws, 6.6)
        bk.text(x + 150, yy, 40, 5, "หน่วย ซม.²", 4.2, align=0x0002 | 0x0080)
        bk.text(x, yy + 4, 190, 7, "5. เฉือนทางเดียว (ONE-WAY SHEAR) ACI 11.3.1.1", 6.0, BLUE, bold=True)
        bk.text(x, yy + 11, 190, 6, f"ที่ระยะ d จากผิวตอม่อ · φVc = φ·{0.53 if sdm else 0.29}√fc′·b·d"
                + (" · เข็มคร่อมหน้าตัดคิด (x + D/2)/D ของแรงเข็ม" if A["n"] else ""), 4.6)
        rws = [("ทิศ", "b ม.", "d มม.", "Vu กก.", "φVc กก.", "ผล")]
        for dd in A["dirs"]:
            rws.append((dd["dir"], f"{dd['B']:.2f}", f"{d * 1000:.1f}", f"{dd['Vu']:,.0f}", f"{dd['Vc']:,.0f}",
                        res(dd["v_ok"])))
        yy = bk.table(x, yy + 17, [14, 24, 26, 42, 42, 30], rws, 6.6)
        pn = A["punch"]
        bk.text(x, yy + 4, 190, 7, "6. เฉือนสองทางรอบตอม่อ (TWO-WAY SHEAR) ACI 11.12.2.1", 6.0, BLUE,
                bold=True)
        k_ = "" if sdm else "½ × "
        bk.text(x, yy + 11, 188, 5, f"φVc1 = {k_}φ0.53(1 + 2/βc)√fc′·b0·d (11-33) · φVc2 = {k_}φ0.27(αs·d/b0 + 2)√fc′·b0·d (11-34)", 4.6)
        bk.text(x, yy + 16.3, 188, 5, f"φVc3 = {k_}φ1.06√fc′·b0·d (11-35) · φVc = min · Vu = ΣFz·(A − Ap)/A ≤ φVc", 4.6)
        yy = bk.table(x, yy + 22, [24, 20, 16, 24, 24, 24, 24, 22, 12], [
            ("b0 มม.", "d มม.", "βc/αs", "φVc1", "φVc2", "φVc3", "φVc", "Vu", "ผล"),
            (f"{pn['b0'] * 1000:,.0f}", f"{d * 1000:.1f}", f"1/{pn['alpha']}", *(f"{v:,.0f}" for v in pn["eq"]),
             f"{pn['Vc']:,.0f}", f"{pn['Vu']:,.0f}", res(pn["ok"]))], 6.6)
        pp_ = A.get("pile_punch")
        if A["n"] and pp_ and pp_.get("Vc"):
            bk.text(x, yy + 4, 190, 7, "7. เฉือนทะลุรอบหัวเข็ม (PILE PUNCHING SHEAR)", 6.0, BLUE, bold=True)
            bk.text(x, yy + 11, 190, 6, "เส้นวิกฤตห่างหัวเข็ม d/2 นับเฉพาะด้านที่อยู่ในฐาน · αs 40/30/20 · Vu = แรงเข็มทั้งต้น", 4.4)
            yy = bk.table(x, yy + 17, [24, 20, 16, 24, 24, 24, 24, 22, 12], [
                ("b0 มม.", "d มม.", "βc/αs", "φVc1", "φVc2", "φVc3", "φVc", "Vu", "ผล"),
                (f"{pp_['b0'] * 1000:,.0f}", f"{d * 1000:.1f}", f"1/{pp_['alpha']}", *(f"{v:,.0f}" for v in pp_["eq"]),
                 f"{pp_['Vc']:,.0f}", f"{pp_['Vu']:,.0f}", res(pp_["r"] <= 1 + 1e-9))], 6.6)
        elif A["n"]:
            yy = bk.plain(x, yy + 4, 188, ["7. เฉือนทะลุรอบหัวเข็ม: เส้นวิกฤตเลยขอบฐาน · ตรวจเป็นเฉือนทางเดียว (ข้อ 5)"], True, 4.8) - 2
        ok = r["ok"]
        bk.plain(x, yy + 6, 188, [f"สรุป {r['mark']}: " + ("ผ่านทุกข้อ" if ok else "ไม่ผ่าน — ดูข้อที่ขึ้น NG"),
                                  "เหมือนการ์ดฐานรากและผลผ่าน/ไม่ผ่านในโมเดล (สูตรเดียวกัน)"], ok, 5.0)


# ---- slabs ---------------------------------------------------------------------------

def slab_rows(res_all, data, critical=False) -> list:
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    b_ = res_all["basis"]
    D_, L_ = C.factors(b_)
    level_rooms = {}
    for sl in E["slabs"]:
        level_rooms.setdefault(sl.get("floor", 0), []).append(sl["room"])
    out = []
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"], {})
        if sl.get("ground") or sp.get("ground") or B.is_precast(sp):
            continue                                  # พื้นสำเร็จรูป: checked by the supplier's table
        rm = sl["room"]
        t = float(sp.get("t", 0.10))
        S, Lg = sorted((float(rm["w"]), float(rm["d"])))
        dead = t * b_["concrete"] + b_["finish"] + (res_all.get("wall_on_slab") or {}).get(
            (int(sl.get("floor", 0)), round(rm["x"], 3), round(rm["y"], 3)), 0.0)    # walls on the slab
        ll_rm = C.room_live(b_, rm)[0]                # ห้องโถง บันได ทางเดิน … (กฎกระทรวง 2566 ข้อ 11)
        wu = D_ * dead + L_ * ll_rm
        disc = C.discontinuous_edges(rm, level_rooms.get(sl.get("floor", 0), []))
        m = S / Lg
        bar = R.parse_bar(sp.get("bars"))
        d = t - R.slab_cover(sp, rm) - (bar.d / 2000.0 if bar else 0.005)
        asmin = (0.0025 if bar and bar.kind == "RB" else 0.0018) * 100 * t * 100
        if m < 0.5:
            Ms_p = wu * S * S / (10.0 if disc <= 2 else 8.0)
            Ms_n = wu * S * S / 10.0 if disc <= 2 else 0.0
            Ml_p = Ml_n = 0.0
            kind = "One-way Slab"
        else:
            cn, cp, cd = coef(m, disc)
            ln, lp, ld = coef(1.0, disc)
            Ms_n, Ms_p = max(cn, cd) * wu * S * S, cp * wu * S * S
            Ml_n, Ml_p = max(ln, ld) * wu * S * S, lp * wu * S * S
            kind = "Two-way Slab"
        dcm = d * 100
        dlong = dcm - (bar.d / 10.0 if bar else 1.0)      # the long-span bars lie on the short-span ones
        need = {k: max(_as_need(v, 100, dcm if k[0] == "s" else dlong, bar, b_, mc=True), asmin) if v > 0 else asmin
                for k, v in (("s+", Ms_p), ("s-", Ms_n), ("l+", Ml_p), ("l-", Ml_n))}
        sp_ = {k: _spacing(v, bar, t) for k, v in need.items()}
        ok = bar is not None and bar.s and all(bar.s <= s + 1e-6 for s in sp_.values() if s)
        # what the slab can carry: the steel laid against the steel the moments need
        prov = bar.area / bar.s if bar and bar.s else 0.0       # cm² per metre width
        need_m = max((_as_need(v, 100, dd_, bar, b_, mc=True) for v, dd_ in ((Ms_p, dcm), (Ms_n, dcm), (Ml_p, dlong),
                                                                      (Ml_n, dlong)) if v > 0), default=0.0)
        use = min(need_m / prov, 9.99) if prov else 9.99
        live_cap = max((wu / use - D_ * dead) / L_, 0.0) if use > 0 else 0.0
        out.append({"mark": sl["mark"], "name": rm.get("name", ""), "floor": int(sl.get("floor", 0)), "S": S, "L": Lg, "m": m, "t": t, "d": d,
                    "bar": bar, "wu": wu, "sdm": b_.get("method") == "SDM", "dead": dead, "ll": ll_rm, "fin": b_["finish"], "kind": kind,
                    "M": {"s+": Ms_p, "s-": Ms_n, "l+": Ml_p, "l-": Ml_n}, "As": need, "s": sp_, "ok": ok,
                    "disc": disc, "use": use, "live_cap": live_cap})
    if critical:
        best = {}
        for r in out:
            if r["mark"] not in best or r["S"] * r["L"] > best[r["mark"]]["S"] * best[r["mark"]]["L"]:
                best[r["mark"]] = r
        out = list(best.values())
    return out


def slab_pages(bk, res_all, data, critical=False, floors=None):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPen

    from core.wanic_calc_book import BLUE, GREEN, INK, RED
    # the owner (30 Nov): «แสดงรายการคำนวณพื้นทุกชิ้น ทุกชั้น … ให้แสดงด้วยว่าเป็นพื้นอะไร» — every
    # slab of every floor (the critical book too), named by its floor and its room
    rows = sorted([r for r in slab_rows(res_all, data, False) if floors is None or int(r["floor"]) in floors],
                  key=lambda r: (r["floor"], r["mark"]))
    per = 4
    mm = bk.mm
    for start in range(0, len(rows), per):
        bk.slab_k = getattr(bk, "slab_k", 0) + 1
        bk.page(f"พื้นชั้น {int(rows[start]['floor']) + 1}", f"Slab-{bk.slab_k}")
        for i, r in enumerate(rows[start:start + per]):
            x = 12 + i * 97
            # the panel drawn ≤ 54 mm and the card 6 mm higher, rows 6.2 mm: the fourth card ends above the
            # signature (review 23 Dec, Slab-1: the name was written over the last card's lines)
            sc = 54.0 / max(r["L"], 1.0)
            pw, ph = r["L"] * sc, r["S"] * sc
            bk.p.setPen(QPen(INK, 2))
            bk.p.drawRect(QRectF((x + 10) * mm, (94 - ph) * mm, pw * mm, ph * mm))
            bk.text(x + 10, 94 - ph - 8, pw, 6, f"{r['L']:.2f}", 5.5, align=0x84)
            bk.text(x, 94 - ph, 9, ph, f"{r['S']:.2f}", 5.5, align=0x84)
            bk.text(x, 95, 90, 6, f"({r['mark']}) ชั้น {r['floor'] + 1} · พื้น{r['name']}", 5.5, BLUE, align=0x84)
            bar = r["bar"]
            bn = f"{bar.kind}{bar.d}" if bar else "-"
            fmt = lambda s: f"{bn}@{s:.3f}".rstrip("0").rstrip(".") if s else "-"   # noqa: E731
            body = [("น้ำหนักบรรทุกจร", "kg/m²", (f"{r['ll']:.2f}", BLUE)),
                    ("ปูพื้น + ฝ้า", "kg/m²", (f"{r['fin']:.2f}", BLUE)),
                    ("Short Span (S)", "m.", f"{r['S']:.2f}"), ("Long Span (L)", "m.", f"{r['L']:.2f}"),
                    ("m = S/L", "", f"{r['m']:.2f}"), ("หนา (t)", "cm.", (f"{r['t'] * 100:.0f}", BLUE)),
                    ("d", "cm.", f"{r['d'] * 100:.1f}"), ("ขนาดเหล็ก", "", (bn, BLUE)),
                    (("น้ำหนักรวม wu (คูณค่าน้ำหนัก)" if r.get("sdm") else "น้ำหนักรวม w (น้ำหนักใช้งาน WSD)"),
                     "kg/m²", f"{r['wu']:,.2f}"),
                    ("Ms+", "kg-m", f"{r['M']['s+']:,.2f}"), ("Ms−", "kg-m", f"{r['M']['s-']:,.2f}"),
                    ("Ml+", "kg-m", f"{r['M']['l+']:,.2f}"), ("Ml−", "kg-m", f"{r['M']['l-']:,.2f}"),
                    ("@ เหล็กล่างสั้น", "m.", fmt(r["s"]["s+"])), ("@ เหล็กบนสั้น", "m.", fmt(r["s"]["s-"])),
                    ("@ เหล็กล่างยาว", "m.", fmt(r["s"]["l+"])), ("@ เหล็กบนยาว", "m.", fmt(r["s"]["l-"])),
                    ("ใช้ตามแบบ", "", (fmt(bar.s) if bar and bar.s else "-", BLUE)),
                    (r["kind"], f"ไม่ต่อเนื่อง {r['disc']}", ("OK" if r["ok"] else "NG", GREEN if r["ok"] else RED))]
            bk.table(x, 103, [44, 20, 26], body, 6.2, left=True)
            bk.plain(x, 104 + len(body) * 6.2, 90, [
                f"น้ำหนักที่กระทำ {r['dead'] + r['ll']:,.0f} กก./ตร.ม.",
                f"(ตัวพื้น+ปูพื้น {r['dead']:,.0f} · คน/ของ {r['ll']:,.0f})",
                f"พื้นรับคน/ของได้ ≈ {min(r['live_cap'], 9999):,.0f} กก./ตร.ม.",
                f"เหล็กใช้กำลังไป {r['use'] * 100:,.0f} % → " + (
                    "ผ่าน" if r["ok"] else "ไม่ผ่าน" if r["use"] > 1.0
                    else "กำลังพอ แต่เหล็กห่างเกินข้อกำหนด/น้อยกว่าขั้นต่ำ — ลดระยะเรียง")], r["ok"], 4.8)
        bk.text(12, 270, 270, 6, "อ้างอิง วสท. / ACI 318-63 วิธีที่ 2 · พื้นทางเดียว wL²/10 (ต่อเนื่อง)", 5.0)
        bk.text(12, 276, 270, 6, "As ≥ 0.0018bt (SD40) / 0.0025bt (SR24) · ระยะเรียง ≤ 3t และ ≤ 45 ซม.", 5.0)


# ---- the roof ------------------------------------------------------------------------

def roof_page(bk, res_all):
    from core.wanic_calc_book import BLUE, GREEN, RED
    ms = [m for m in res_all["members"] if m.group == "roof"]
    if not ms:
        return
    bk.page("โครงหลังคา", "Roof-1")
    y = 36
    for m in ms:
        # the demand and the capacity wrap inside the card (review 23 Dec: the end of the line was cut off)
        body = (bk.wrap(f"แรงที่เกิด: {m.demand}", 368, 5.6)
                + bk.wrap(f"กำลังที่รับได้: {m.capacity}" + (f"   ·   {m.note}" if m.note else ""), 368, 5.6))
        tall = 7 + 6 * len(body) + 6.5 + 4
        if y + tall > 236:                                     # the card ends above the references
            bk.page("โครงหลังคา", "Roof-2")
            y = 36
        bk.text(14, y, 250, 7, m.name, 6.4, bold=True)
        if m.name.startswith("พื้นที่หลังคา"):                 # a quantity, not a strength check (review 23 Dec)
            bk.text(330, y, 60, 7, "ข้อมูลประกอบ", 6.4, BLUE, bold=True)
        else:
            bk.text(330, y, 60, 7, ("OK" if m.ok else "NG") + f"  ({m.ratio:.2f})", 6.4, GREEN if m.ok else RED,
                    bold=True)
        yy = y + 7
        for k_, ln in enumerate(body):
            bk.text(24 + (3 if k_ and not ln.startswith(("แรงที่เกิด", "กำลังที่รับได้")) else 0), yy, 368, 6, ln, 5.6)
            yy += 6
        y = bk.plain(24, yy + 0.5, 370, m.plain_text(), m.ok, 5.4) + 3
    bk.text(12, 238, 290, 6, "อ้างอิง AISC ASD: Fb = 0.60Fy (เหล็กรูปพรรณ) · Z ต้องการ = M / Fb · แอ่นตัว แป/อกไก่/อเส L/240 · จันทัน L/360", 5.0)
    bk.text(12, 244, 290, 6, "แรงลมคิดแรงยก Cp 0.7 · 0.6D + W และ D + 0.75L + 0.75W (กฎกระทรวง 2566 ข้อ 6) · ไม้ตามค่าที่ใช้ออกแบบ", 5.0)


# ---- earthquake / wind moments on the beams ---------------------------------------------

def attach_lateral_moments(res_all, data):
    """Me (kg·m) on each beam end from the portal method: the column moments
    above and below a joint (V·h/2 each) shared by the beams that meet there."""
    from core import wanic_lateral as LT
    if not LT.wanted(data):
        return
    lat = LT.analyse(data)
    by_floor = {}
    for c in lat["checks"]:
        Mc = c["Vc"] * lat["H"] / 2
        by_floor[c["floor"]] = max(by_floor.get(c["floor"], 0.0), Mc)
    for m in res_all["members"]:
        res = m.diagram
        if m.group != "beam" or res is None or not hasattr(res, "level") or getattr(res, "ground", False):
            continue
        lv = int(res.level)
        below = by_floor.get(lv - 1, 0.0)
        above = by_floor.get(lv, 0.0)
        res.me = (below + above) / 2


def critical_members(res_all) -> dict:
    """Keep the most stressed beam of each (mark, level) and the most loaded
    column card of each (mark, floor)."""
    keep, best = [], {}
    for m in res_all["members"]:
        res = m.diagram
        if m.group == "beam" and res is not None and hasattr(res, "spec"):
            key = (res.mark, res.level)
            if key not in best or m.ratio > best[key].ratio:
                best[key] = m
            continue
        keep.append(m)
    keep += list(best.values())
    cards, cb = [], {}
    for c in res_all.get("cards") or []:
        key = (c["mark"], c["floor"])
        if key not in cb or c["P"] > cb[key]["P"]:
            cb[key] = c
    cards = list(cb.values())
    return {**res_all, "members": keep, "cards": cards, "_all_members": list(res_all["members"])}
