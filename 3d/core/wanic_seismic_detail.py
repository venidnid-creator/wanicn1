# SPDX-License-Identifier: GPL-3.0-or-later
"""รายละเอียดเสริมเหล็กต้านแผ่นดินไหว — อาคารขนาดเล็ก (คู่มือการก่อสร้างอาคารขนาดเล็กในพื้นที่เสี่ยงภัย
แผ่นดินไหว กรมโยธาธิการและผังเมือง, ประกอบกฎกระทรวงการรับแรงสั่นสะเทือนของแผ่นดินไหว พ.ศ. 2564).

When the building stands in the seismic law's area (``wanic_lateral.params_of(data)["eq_on"]``) every
mark of the library is held to the manual's detailing:

* เสา — the narrow side ≥ 20 cm, the main bars 1–6 % of the section, ≥ 4 bars of ≥ 12 mm, ties ≥ 6 mm
  at 7.5 cm (the manual ≤ 10 cm; the DPT earthquake houses and 8 d_b of DB12) over 50 cm at the top and the bottom of each storey (≤ 20 cm between), at least 3 ties
  through the beam joint, 135° hooks running on 6 d_b (≥ 5 cm), the laps ≥ 50 cm.
* คาน (span ≤ 5 m) — ≥ 15 cm wide, ≥ 4 bars of ≥ 12 mm, stirrups ≥ 6 mm at ≤ 10 cm over 80 cm from each
  column (≤ 20 cm between), 135° hooks 6 d_b (≥ 5 cm).
* ฐานรากแผ่ — ≥ 20 cm thick, the bottom ≥ 1.00 m below the ground, dowels ≥ 45 cm into it: the stump's own
  bars, straight to the bottom mesh and the 90° leg on it (:func:`core.wanic_rc.foot_leg`).

The plain spacing in the library (e.g. RB6@0.15) is the middle zone; the end zones are drawn and
scheduled at :data:`END_S`.
"""
from __future__ import annotations

END_S = 0.10                     # the end zones (m)
MID_S = 0.20                     # between them
COL_END = 0.50                   # length of the column's end zone (m)
BEAM_END = 0.80                  # length of the beam's end zone (m)


def applies(data) -> bool:
    from core import wanic_lateral as LT
    return bool(LT.params_of(data).get("eq_on"))


def checks(data) -> list:
    """[(mark, kind, ok, text)] — every column, stump, beam and footing mark used by the building."""
    from core import wanic_building as B
    from core import wanic_rc as R
    E = B.elements(data)
    lib = E["lib"]
    used = {c.get("mark") for c in E.get("columns", []) + E.get("stumps", [])} \
        | {e.get("mark") for e in E.get("beams", [])} \
        | {f.get("mark") for f in E.get("footings", [])}
    out = []
    for mark in sorted(m for m in used if m in lib):
        sp = lib[mark]
        kind = sp.get("kind")
        if kind in ("column", "stump"):
            b, h = float(sp.get("b", 0) or 0), float(sp.get("h", 0) or 0)
            main, tie = R.parse_bar(sp.get("main")), R.parse_bar(sp.get("tie"))
            rho = main.n * main.area / (b * h * 1e4) if main and main.n and b * h else 0.0
            bad = []
            if min(b, h) < 0.20 - 1e-9:
                bad.append(f"ด้านแคบ {min(b, h) * 100:.0f} ซม. < 20 ซม.")
            if not main or main.n < 4 or main.d < 12:
                bad.append("เหล็กยืน ≥ 4 เส้น Ø ≥ 12 มม.")
            if not (0.01 - 1e-9 <= rho <= 0.06 + 1e-9):
                bad.append(f"เหล็กยืน {rho * 100:.2f} % (ต้อง 1–6 %)")
            if not tie or tie.d < 6:
                bad.append("ปลอก Ø ≥ 6 มม.")
            if tie and tie.s and tie.s > MID_S + 1e-9:
                bad.append(f"ปลอกช่วงกลาง @{tie.s:.2f} > {MID_S:.2f} ม.")
            out.append((mark, kind, not bad, "; ".join(bad) if bad else
                        f"{b * 100:.0f}×{h * 100:.0f} ซม. {sp.get('main')} ({rho * 100:.2f} %) · ปลอก "
                        f"{tie.kind}{tie.d}@{R.COL_END_S:.3f} ช่วงปลาย {COL_END * 100:.0f} ซม. บน-ล่าง (ตามแบบ) · "
                        f"@{min(tie.s, MID_S):.2f} ช่วงกลาง · ในข้อต่อ ≥ 3 ปลอก · ขอ 135° ยาว 6d ≥ 75 มม."))
        elif kind == "beam":
            b = float(sp.get("b", 0) or 0)
            top, bot, st = (R.parse_bar(sp.get(k)) for k in ("top", "bot", "stir"))
            n = (top.n if top else 0) + (bot.n if bot else 0)
            bad = []
            if b < 0.15 - 1e-9:
                bad.append(f"กว้าง {b * 100:.0f} ซม. < 15 ซม.")
            if n < 4 or min(top.d if top else 0, bot.d if bot else 0) < 12:
                bad.append("เหล็กยืน ≥ 4 เส้น (บน 2 ล่าง 2) Ø ≥ 12 มม.")
            if not st or st.d < 6:
                bad.append("ปลอก Ø ≥ 6 มม.")
            if st and st.s and st.s > MID_S + 1e-9:
                bad.append(f"ปลอกช่วงกลาง @{st.s:.2f} > {MID_S:.2f} ม.")
            # the drawings' end zones (R.end_stirrups: 2h at min(s, d/4)) against the manual's 80 cm @ ≤ 10 cm
            zone, e_ = R.end_stirrups(sp)
            if zone < BEAM_END - 1e-9 or e_ > END_S + 1e-9:
                bad.append(f"ปลอกปลายคาน {zone:.2f} ม. @{e_:.3f} — ต้องยาว ≥ {BEAM_END:.2f} ม. @≤ {END_S:.2f}"
                           " (เพิ่มความลึกคานหรือลดระยะปลอก)")
            out.append((mark, kind, not bad, "; ".join(bad) if bad else
                        f"กว้าง {b * 100:.0f} ซม. บน {sp.get('top')} ล่าง {sp.get('bot')} · ปลอก "
                        f"{st.kind}{st.d}@{e_:.3f}".rstrip("0") + f" ช่วง {zone * 100:.0f} ซม. จากหน้าเสาทั้งสองปลาย (ตามแบบ) · "
                        f"@{min(st.s, MID_S):.2f} ช่วงกลาง · ขอ 135° ยาว 6d ≥ 75 มม."))
        elif kind == "footing":
            t, dep = float(sp.get("t", 0) or 0), float(sp.get("depth", 0) or 0)
            piles = int(float(sp.get("piles") or 0))
            bad = []
            if t < 0.20 - 1e-9:
                bad.append(f"หนา {t * 100:.0f} ซม. < 20 ซม.")
            if not piles and dep < 1.00 - 1e-9:
                bad.append(f"ลึก {dep:.2f} ม. < 1.00 ม.")
            # the dowels are the stump's own bars: down to the bottom mesh, then the 90° leg on it — the
            # length in the footing worked out, not «≥ 45 ซม.» in a 30 cm footing (review 23 Dec)
            at = {(round(float(f_["x"]), 3), round(float(f_["y"]), 3)) for f_ in E.get("footings", [])
                  if f_.get("mark") == mark}
            st_bars = [R.parse_bar(lib.get(s_.get("mark"), {}).get("main")) for s_ in E.get("stumps", [])
                       if (round(float(s_["x"]), 3), round(float(s_["y"]), 3)) in at]
            st_bars = [b_ for b_ in st_bars if b_] or [R.parse_bar("4-DB12")]
            mb = max(st_bars, key=lambda b_: b_.d)
            mesh = R.parse_bar(sp.get("bars") or "DB12@0.15")
            straight = max(t - 0.075 - 2 * (mesh.d if mesh else 12) / 1000.0, 0.0)
            leg = R.foot_leg(mb, max(float(sp.get("w", 1.0) or 1.0) / 2 - 0.15, 0.10))
            emb = straight + leg
            if emb < 0.45 - 1e-9:
                bad.append(f"เหล็กเดือยฝังในฐาน {emb * 100:.0f} ซม. < 45 ซม. (เพิ่มความหนาฐาน)")
            dw = ", ".join(sorted({f"{b_.kind}{b_.d}" for b_ in st_bars}))
            out.append((mark, kind, not bad, "; ".join(bad) if bad else
                        f"หนา {t * 100:.0f} ซม. ลึก {dep:.2f} ม. · เหล็กเดือย = เหล็กยืนตอม่อ {dw} ลงถึงตะแกรงล่าง "
                        f"ตรง {straight * 100:.0f} + งอฉาก {leg * 100:.0f} = {emb * 100:.0f} ซม. ≥ 45 ซม."
                        + (" · หัวเข็มยึดเข้าฐานรับแรงด้านข้าง" if piles else "")))
    return out
