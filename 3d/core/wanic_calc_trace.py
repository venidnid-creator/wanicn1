"""เส้นทางถ่ายน้ำหนักทีละจุด — the calc book's step-by-step load path (owner, 16 Dec «แต่ละจุดที่ส่งถ่ายน้ำหนัก
ให้เขียนขั้น เช่น รับน้ำหนักมาจากชุดหลังคา ลงบนเสาบน มีกี่กิโลกรัม แต่ละจุด และเสารับน้ำหนักได้กี่กิโลกรัม และถ่าย
น้ำหนักไปไหนต่อ … จนถึงเสาเข็ม กรณีพื้น 1 ทาง 2 ทาง พาดที่คานชุดไหนก็ให้บวกน้ำหนักรวมกับคานไปด้วย»).

For every column line, from the roof down: each beam that rests on the joint with what loads it (its own
weight, the one-way / two-way slabs, the walls, the roof) and the reaction it hands to the joint; the column
under the joint with the sum, its own weight, what it can take and where it goes next; at the bottom the
stump, the footing with its weight and the soil over it, and the piles. Service loads (no load factor), kg —
the numbers of the analysis itself (``res_all["col_src"]``, the cards, the footing rows)."""
from __future__ import annotations

import re

from core import wanic_calc as C


def _level_name(lv: int, n: int) -> str:
    if lv >= n:
        return "ระดับหลังคา (คานหลังคา)"
    if lv == 0:
        return "ระดับคานคอดิน (ชั้น 1)"
    return f"ระดับพื้นชั้น {lv + 1}"


def _storey_name(f: int) -> str:
    return "ตอม่อ" if f < 0 else f"เสาชั้น {f + 1}"


def _tension(spec, b_) -> float:
    """φAs·fy of the column bars (factored, kg; tension alone, φ 0.90)."""
    from core import wanic_rc as R
    main = R.parse_bar(spec.get("main"))
    As = (main.n * main.area) if main and main.n else 0.0
    return 0.90 * As * C.fy_of(main, b_)


def chains(res_all, data) -> list:
    """[{"key": (x, y), "mark", "steps": [(kind, text, kg or None, cap or None, use or None)]}] — one chain
    a column line, roof to piles."""
    from core import wanic_building as B
    b_ = res_all["basis"]
    f_ = (sum(C.factors(b_)) / 2.0) or 1.0
    src = res_all.get("col_src") or {}
    cards = res_all.get("cards") or []
    by = {}
    for c in cards:
        by.setdefault((round(c["x"], 3), round(c["y"], 3)), {})[int(c["floor"])] = c
    levels = sorted({lv for (_k, lv) in src} | {0})
    n = max(levels) if levels else 1
    E = B.elements(data)
    n = max(n, int(E.get("n") or n))
    from core.wanic_calc_book import column_capacity
    foot_m = {}
    for m in res_all.get("members") or []:
        if m.group != "footing" or "แรงถอน" in m.name or "ซ้อนกัน" in m.name:
            continue
        g = re.search(r"ที่ \((-?[\d.]+), (-?[\d.]+)\)", m.name)
        if g:
            foot_m[(round(float(g.group(1)), 2), round(float(g.group(2)), 2))] = m
    out = []
    for k_ in sorted(by, key=lambda q: (q[1], q[0])):
        byf = by[k_]
        steps = []
        run = 0.0                                     # service kg on the joint so far
        top = max(byf)
        for lv in range(n, -1, -1):
            got = src.get((k_, lv)) or []
            if not got and lv > top + 1:
                continue
            steps.append(("level", _level_name(lv, n), None, None, None))
            add = 0.0
            for e in got:
                R_ = float(e.get("Rs") or 0.0)
                steps.append(("beam", f"{e['beam']} → แรงปฏิกิริยาส่งลงจุดนี้ {R_:,.0f} กก."
                              + (" (ยกขึ้น — ช่วงสั้นติดช่วงยาว)" if R_ < 0 else ""), R_, None, None))
                for a, b, ss in e.get("spans") or []:
                    if not ss:
                        continue
                    tot = sum(v for _t, v in ss)
                    parts = " + ".join(f"{t} {v:,.0f}" for t, v in ss)
                    steps.append(("src", f"ช่วง {a:.2f}–{b:.2f} ม. (ยาว {b - a:.2f}): {parts} = {tot:,.0f} กก./ม.",
                                  None, None, None))
                add += R_
            run += add
            f = lv - 1                                # the storey under this level (−1 the stump)
            c = byf.get(f)
            if c is None:
                continue
            spec = c["spec"]
            Pu = float(c["P"])                        # the design load of the card (factored, the live cut)
            own = float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * float(b_.get("concrete", 2400.0)) * \
                float(c.get("H", 0.0))                # its own weight: b × h × H × concrete
            Ps = run + own                            # service load on top of the joint below
            cap = column_capacity(spec, b_)
            size = (f"{_storey_name(f)} {c['mark']} {float(spec.get('b', 0.2)) * 100:.0f}×"
                    f"{float(spec.get('h', 0.2)) * 100:.0f} ซม. สูง {float(c.get('H', 0)):.2f} ม.")
            nxt = ("ส่งต่อลงฐานราก" if f < 0 else
                   f"ส่งต่อลง{_level_name(f, n)}" if f > 0 else "ส่งต่อลงระดับคานคอดิน → ตอม่อ")
            if Ps < 0.0 or Pu < 0.0:
                # ปลายคานช่วงสั้นที่ต่อกับช่วงยาว (คานต่อเนื่อง) ยกตัวขึ้น: the joint pulls the column up — say so,
                # never a negative "load"; the uplift itself is checked on the footing page (แรงถอน)
                steps.append(("column", f"{size}: น้ำหนักสะสมจากด้านบน+คานชั้นนี้ {run:,.0f} + น้ำหนักเสา {own:,.0f} = แรงดึงขึ้น (ถอน) "
                              f"{-Ps:,.0f} กก. (ใช้งาน) — ปลายคานช่วงสั้นที่ต่อกับช่วงยาวยกตัว เสารับแรงดึงด้วยเหล็กยืน "
                              f"φAs·fy {_tension(spec, b_):,.0f} กก. → ส่งแรงถอนลงฐานราก ตรวจน้ำหนักฐาน+ดินถมกดไว้",
                              Ps, None, None))
            else:
                steps.append(("column", f"{size}: น้ำหนักสะสมจากด้านบน+คานชั้นนี้ {run:,.0f} + น้ำหนักเสา {own:,.0f} = {Ps:,.0f} กก. (ใช้งาน) · "
                              + (f"ออกแบบ Pu {Pu:,.0f} กก. (คูณค่าน้ำหนัก) " if b_.get("method") == "SDM" else
                               f"ออกแบบ P {Pu:,.0f} กก. (WSD น้ำหนักใช้งาน) ") + f"รับได้ {cap:,.0f} กก. (แรงอัดล้วน) · ใช้ "
                              f"{float(c.get('r', 0)) * 100:,.0f} % รวมโมเมนต์/เสายาว → {nxt}",
                              Ps, cap, float(c.get("r", 0.0))))
            run = Ps
        m = foot_m.get((round(k_[0], 2), round(k_[1], 2)))
        if m is not None:
            Pf = float(m.qty or 0.0) * 1000.0
            steps.append(("level", "ฐานราก", None, None, None))
            st_ = byf.get(-1)
            D1 = float(C.factors(b_)[0]) or 1.0
            Pst = (float(st_["P"]) / D1) if st_ is not None else run
            pic = m.picture or {}
            wt = float(pic.get("w", 0)) * float(pic.get("l", 0)) * float(pic.get("t", 0)) * float(b_.get("concrete", 2400.0))
            soil = Pf - Pst - wt
            how = (f"Pu ตอม่อ {float(st_['P']):,.0f} ÷ {D1:.1f} = {Pst:,.0f} (คิดเป็นน้ำหนักคงที่ทั้งหมด — ฝั่งปลอดภัย)"
                   if st_ is not None and D1 > 1.0 and Pst > 0.0 else
                   f"แรงถอน {-Pst:,.0f} (ตรวจแรงถอนแยกในหน้าฐานราก)" if Pst < 0.0 else f"{Pst:,.0f}")
            steps.append(("footing", f"{m.name}: รับจากตอม่อ {how} + น้ำหนักฐาน {wt:,.0f} + ดินถมบนฐาน {soil:,.0f} "
                          f"= {Pf:,.0f} กก. → {m.capacity} · ใช้ {m.ratio * 100:,.0f} %",
                          Pf, None, m.ratio))
        else:
            steps.append(("level", "ฐานราก", None, None, None))
            steps.append(("footing", f"ส่งลงฐานรากร่วม (CF) — รับจากตอม่อ {run:,.0f} กก. · ดูหน้าฐานราก", run,
                          None, None))
        mark = byf[top]["mark"]
        out.append({"key": k_, "mark": mark, "steps": steps})
    return out


def pages(bk, res_all, data) -> int:
    """The chains, as many a page as fit; returns the pages written."""
    from core.wanic_calc_book import BLUE, GREEN, INK, RED
    try:
        ch = chains(res_all, data)
    except Exception:                                # noqa: BLE001 - the book still prints
        return 0
    if not ch:
        return 0
    n0 = bk.n
    sx0, sy0 = bk.sign_box()
    bottom = sy0 - 2.0
    W = 382.0
    y = None

    def new_page():
        bk.page("เส้นทางถ่ายน้ำหนักทีละจุด (หลังคา → เสาเข็ม)", "Trace")
        note = ("น้ำหนักใช้งาน (D + L ไม่คูณค่าน้ำหนัก) หน่วย กก. · คานแต่ละตัวรวมน้ำหนักตัวคาน พื้นทางเดียว/สองทางที่พาดบนคาน "
                "ผนัง และหลังคา (กก./ม.) แล้วส่งแรงปฏิกิริยาลงจุดเสา · เสาบวกน้ำหนักตัวเอง (b × h × H × 2,400) แล้วส่งต่อลง"
                "ชั้นถัดไปจนถึงฐานรากและเสาเข็ม · " + ("การออกแบบหน้าตัดใช้ Pu ที่คูณค่าน้ำหนักแล้ว (SDM)"
                if (res_all.get("basis") or {}).get("method") == "SDM" else
                "ออกแบบหน้าตัดด้วยหน่วยแรงที่ยอมให้ (WSD) จากน้ำหนักใช้งานนี้โดยตรง"))
        yy = 29.0
        for ln in bk.wrap(note, W, 4.8):
            bk.text(12, yy, W, 6, ln, 4.8, INK)
            yy += 6.0
        return yy + 2.0
    for c in ch:
        lines = []
        for kind, t, kg, cap, use in c["steps"]:
            px = 5.0 if kind in ("beam", "column", "footing") else 4.6 if kind == "src" else 5.4
            ind = {"level": 0, "beam": 4, "src": 10, "column": 4, "footing": 4}[kind]
            for j_, ln in enumerate(bk.wrap(t, W - ind - 2, px, bold=kind in ("level", "column", "footing"))):
                lines.append((kind, ln, px, ind + (3 if j_ else 0), use))
        need = 8 + sum(ln[2] * 1.3 for ln in lines)
        # a column starts on a fresh page only when less than a third of it would fit — the rest
        # carries on over the page with its name again (the 16 Dec book: one column a page, 22 pages)
        if y is None or (y + min(need, 35.0) > bottom and y > 40):
            y = new_page()
        bk.text(12, y, W, 7, f"จุดเสา {c['mark']} ที่ ({c['key'][0]:.2f}, {c['key'][1]:.2f})", 6.0, BLUE, bold=True)
        y += 7.5
        for kind, ln, px, ind, use in lines:
            if y + px * 1.3 > bottom:
                y = new_page()
                bk.text(12, y, W, 7, f"จุดเสา {c['mark']} ที่ ({c['key'][0]:.2f}, {c['key'][1]:.2f}) (ต่อ)", 6.0, BLUE,
                        bold=True)
                y += 7.5
            col = INK
            if kind == "level":
                col = BLUE
            elif kind in ("column", "footing") and use is not None:
                col = GREEN if use <= 1.0 + 1e-9 else RED
            bk.text(12 + ind, y, W - ind, px * 1.3, ln, px, col, bold=kind in ("level", "column", "footing"))
            y += px * 1.3
        y += 4
    return bk.n - n0
