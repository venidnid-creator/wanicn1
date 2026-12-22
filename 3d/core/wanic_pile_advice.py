"""Reading a boring log for the pile: where its tip goes and what to avoid (ข้อ 64).

The rules are those of the owner's lecture «การแปลผลจากข้อมูลการเจาะสำรวจดินและการเลือกใช้ฐานราก
ระบบเสาเข็มที่เหมาะสม» (วิศวกรรมฐานราก, ผศ. ปิยะ รัตนสุวรรณ, pp. 366–371), applied to the log the pile
panel already reads ([depth to m, USCS, N, Su t/m², w %, LL %, fines % passing No. 200] — the last three
optional, as in a «Summary of Test Results»):

* driven piles (p. 370): the tip in a layer of high N at least 5–6 B thick (1.1), no softer layer under it
  (1.1), driving through sand thicker than 5–6 B with N > 30 is hard — pre-bore or bore (1.2), no splice in
  clay whose water content is at its liquid limit (1.4 and item 4);
* bored piles (p. 371): the tip in a layer at least 5–6 D thick with nothing softer under it (2.1); a dry
  process tip not in sand (2.2), not in silty sand SM nor in soil with under 20 % passing No. 200 (p. 368,
  item 7); a dry process tip in clay with at least 2.5–3 D of it below the tip (2.4); a tip in sand → the wet
  process with bentonite (2.3).

Nothing here changes the capacity: the advice sits under the Qa table in the pile panel and the calc book.
"""
from __future__ import annotations

SOURCE = "วิศวกรรมฐานราก (ผศ. ปิยะ รัตนสุวรรณ) หน้า 368–371"
SANDS = ("S", "G")                 # USCS: SW SP SM SC GW GP GM GC — sand / gravel


def _rows(log) -> list:
    out = []
    for r in log or []:
        if not r:
            continue
        r = list(r) + [0.0] * (7 - len(r))
        try:
            out.append([float(r[0]), str(r[1]).upper().strip(), float(r[2] or 0), float(r[3] or 0),
                        float(r[4] or 0), float(r[5] or 0), float(r[6] or 0)])
        except (TypeError, ValueError):
            continue
    return sorted(out, key=lambda r: r[0])


def _layers(log) -> list:
    """[(top, bottom, USCS, N, w, LL, fines)] — each row of the log is the layer down to its depth."""
    top, out = 0.0, []
    for dep, soil, N, _su, w, LL, fines in _rows(log):
        if dep > top:
            out.append((top, dep, soil, N, w, LL, fines))
            top = dep
    return out


def is_sand(soil: str) -> bool:
    return str(soil or "").upper().startswith(SANDS)


def bored(section: str) -> bool:
    return str(section or "").upper().startswith("B")


def advise(log, section: str, L: float, width: float, dry: bool = True) -> list:
    """[(ok, text)] for a pile ``section`` (``width`` B or D, m) whose tip is ``L`` m down the ``log``."""
    lay = _layers(log)
    if not lay or L <= 0:
        return []
    B = max(float(width), 0.05)
    out = []
    i = next((k for k, l_ in enumerate(lay) if l_[0] < L <= l_[1] + 1e-9), len(lay) - 1)
    top, bot, soil, N, _w, _LL, fines = lay[i]
    below = lay[i + 1] if i + 1 < len(lay) else None
    thick = bot - top
    kind = "เข็มเจาะ" if bored(section) else "เข็มตอก"
    ok = thick >= 5 * B - 1e-9
    out.append((ok, f"ปลาย{kind}ลึก {L:g} ม. อยู่ในชั้น {soil} N = {N:g} หนา {thick:.2f} ม. "
                    + (f"≥ 5 เท่าของขนาดเข็ม ({5 * B:.2f} ม.)" if ok else
                       f"< 5–6 เท่าของขนาดเข็ม ({5 * B:.2f}–{6 * B:.2f} ม.) — เลือกความยาวให้ปลายอยู่ในชั้นที่หนากว่า")))
    if below is not None:
        soft = below[3] < N
        out.append((not soft, (f"ชั้นใต้ปลายเข็ม ({below[2]} N = {below[3]:g}) อ่อนกว่าชั้นที่ปลายเข็ม — "
                               "ไม่ควรวางปลายเข็มบนชั้นแข็งที่อยู่เหนือชั้นอ่อน ให้ทะลุลงไปถึงชั้นแข็งถัดไป")
                    if soft else f"ชั้นใต้ปลายเข็ม ({below[2]} N = {below[3]:g}) ไม่อ่อนกว่าชั้นที่ปลายเข็ม"))
    if not bored(section):
        hard = [l_ for l_ in lay if l_[0] < L - 1e-9 and is_sand(l_[2]) and l_[3] > 30
                and min(l_[1], L) - l_[0] > 5 * B]
        for t0, t1, s, n, *_ in hard:
            out.append((False, f"ตอกผ่านชั้นทราย {s} ลึก {t0:g}–{t1:g} ม. หนากว่า 5–6 เท่าของขนาดเข็ม และ N = {n:g} > 30 "
                               "— ตอกยาก เข็มอาจหัก ใช้สว่านเจาะนำก่อนหรือเปลี่ยนเป็นเข็มเจาะ"))
        wet = [l_ for l_ in lay if l_[0] < L and l_[4] > 0 and l_[5] > 0 and l_[4] >= l_[5]]
        for t0, t1, s, _n, w, LL, _f in wet:
            out.append((False, f"ชั้น {s} ลึก {t0:g}–{min(t1, L):g} ม. ความชื้น {w:g}% ถึงขีดจำกัดเหลว LL {LL:g}% "
                               "— อย่าให้รอยต่อเข็มอยู่ในช่วงนี้ (การตอกต้นข้างเคียงดันรอยต่อหลุด) "
                               "หรือใช้เข็มท่อนเดียว / เข็มเจาะ"))
    else:
        if dry and is_sand(soil):
            out.append((False, f"เข็มเจาะระบบแห้ง ปลายอยู่ในชั้นทราย {soil} — น้ำใต้ดินไหลเข้าหลุม ปลายเข็มรับแรงได้น้อย "
                               "ใช้เข็มเจาะระบบเปียก (สารละลายเบนโทไนท์) หรือวางปลายในชั้นดินเหนียว"))
        elif dry and (soil.startswith("SM") or 0 < fines < 20):
            out.append((False, f"ปลายเข็มเจาะระบบแห้งในดิน {soil} ผ่านตะแกรงเบอร์ 200 {fines:g}% — น้ำมักไหลเข้าหลุม"))
        if dry and not is_sand(soil):
            clay_below = bot - L
            k = i + 1
            while k < len(lay) and not is_sand(lay[k][2]):
                clay_below = lay[k][1] - L
                k += 1
            ok2 = clay_below >= 2.5 * B - 1e-9
            out.append((ok2, f"ดินเหนียวใต้ปลายเข็มเจาะหนา {clay_below:.2f} ม. "
                             + ("≥ 2.5–3 เท่าของเส้นผ่านศูนย์กลาง" if ok2 else
                                f"< 2.5–3 เท่าของเส้นผ่านศูนย์กลาง ({2.5 * B:.2f}–{3 * B:.2f} ม.) — อาจกดทะลุลงชั้นล่าง")))
        if not dry and is_sand(soil):
            out.append((True, "ปลายอยู่ในชั้นทราย ใช้เข็มเจาะระบบเปียก สารละลายต้านแรงดันน้ำ ทรายยังแน่นตัว"))
    return out


def html(log, section: str, L: float, width: float, dry: bool = True) -> str:
    rows = advise(log, section, L, width, dry)
    if not rows:
        return ""
    return ("<br><b>ข้อพิจารณาจากผลเจาะสำรวจ</b> (" + SOURCE + ")<br>"
            + "<br>".join(("✔ " if ok else "⚠ ") + t for ok, t in rows))
