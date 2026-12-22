# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""อ่านค่าโครงสร้างจากแบบ ตั้งแต่เสาเข็มถึงหลังคา (owner, 3 Dec «หลังจากนำเข้าไฟล์ pdf แล้ว ผมต้องการให้อ่าน
ตั้งแต่เสาเข็มถึงหลังคา … อ่านจากหลังคาถึงเสาเข็ม หรือจากเสาเข็มถึงหลังคาก็ได้»).

The values of the «หลังคา → เสาเข็ม» tab read off the sheets themselves — the text of the PDF where it
has text, else the picture of the page (:mod:`core.wanic_ocr`):

* sheet numbers and scales from the title blocks (S-02, A-04, 1:100) — which sheets are structure;
* เสาเข็ม: size and length from the general notes («เข็ม … 0.15 ม. ยาว 6.00 ม.», «I-0.18x0.18x6.00»);
* ฐานราก: the sizes on the footing plan («(F1.30x1.30),C1»), the commonest the typical F1;
* เสา / คานคอดิน / คาน / คานหลังคา: a section's mark (C1, GB1, B1, RB1) with the two dimensions
  drawn beside it (b × h);
* พื้น: «S1 … t = 0.10»; ระดับ: the levels on the elevations (+0.50, +3.50) → floor-1 lift and storey height;
* ความชันหลังคา «30°»; คอนกรีต fc′ and เหล็ก SD40 / SR24 from the notes.

Each value comes with the page it was read from, so the tab says where it came from and the user checks it.
Nothing here needs Qt.
"""
from __future__ import annotations

import re
from collections import Counter

#: a dimension written on a section: 0.20, .40, 0.225
_DIM = re.compile(r"^[^\d]{0,2}(\d?\.\d{2,3})[^\d]{0,2}$")
_MARK = re.compile(r"^\(?\s*(GB|RB|SB|CN|C|B)\s*-?\s*(\d{1,2})\s*X?\s*\)?$", re.I)
_FOOT = re.compile(r"F\s*(\d\.\d{2})\s*[xX×*]\s*(\d\.\d{2})")
_CODE = re.compile(r"^(EE|SN|SA|ME|AC|A|S|E|M|P|D)\s*[-.]\s*(\d{1,3})$", re.I)
_SCALE = re.compile(r"1\s*:\s*(\d{2,3})\b")
_LEVEL = re.compile(r"(?:^|[^\d])[+±]\s*(\d{1,2}\.\d{2})")


def _norm(t: str) -> str:
    t = str(t or "").replace("×", "x").replace("Ø", "ø")
    t = re.sub(r"(?<=\d)[oO](?=\d)|(?<=\.)[oO]|(?<=\d)[oO](?=\b)", "0", t)       # OCR: O for 0
    t = re.sub(r"(?<=\d)\s*,\s*(?=\d{2}\b)", ".", t) if re.search(r"\d,\d{2}\b", t) and "x" in t else t
    return t.strip()


def text_tokens(path: str, index: int) -> list:
    """The PDF's own text on a page, as (x0, y0, x1, y1, text, 1.0) in the shown page's points."""
    import pymupdf
    out = []
    with pymupdf.open(path) as doc:
        pg = doc[index]
        M = pg.rotation_matrix
        for b in pg.get_text("dict").get("blocks") or []:
            for ln in b.get("lines") or []:
                t = "".join(s.get("text", "") for s in ln.get("spans") or []).strip()
                if t:
                    r = pymupdf.Rect(ln["bbox"]) * M
                    out.append((r.x0, r.y0, r.x1, r.y1, t, 1.0))
    return out


def _code_scale(tokens) -> tuple:
    code, scales = "", []
    for *_b, t, _c in tokens:
        u = _norm(t).upper().replace(" ", "")
        m = _CODE.match(u)
        if m:
            code = f"{m.group(1)}-{int(m.group(2)):02d}"
        for s in _SCALE.finditer(u):
            v = int(s.group(1))
            if 20 <= v <= 500:
                scales.append(v)
    return code, scales


def _near_dims(tokens, mark_box, radius):
    """The dimensions (0.10–1.20 m) written within ``radius`` points of a section's mark."""
    cx, cy = (mark_box[0] + mark_box[2]) / 2, (mark_box[1] + mark_box[3]) / 2
    out = []
    for x0, y0, x1, y1, t, _c in tokens:
        m = _DIM.match(_norm(t))
        if not m:
            continue
        v = float(m.group(1))
        if not 0.10 <= v <= 1.20:
            continue
        d = (((x0 + x1) / 2 - cx) ** 2 + ((y0 + y1) / 2 - cy) ** 2) ** 0.5
        if d <= radius:
            out.append((d, v))
    return [v for _d, v in sorted(out)]


def read(path: str, pages: list, progress=None, ocr: bool | None = None) -> dict:
    """{key: {"value", "page" (1-based), "text"}} for the keys of ``wanic_pdfplan.SPEC_FIELDS`` that the
    sheets give, plus "fc", "fy" and "levels"; sets ``p.code`` and, for a page drawn without text, its scale.
    ``progress(i, n, what)`` is called as it goes (return False to stop); ``ocr`` None = when needed."""
    from core import wanic_ocr as O
    n = len(pages)
    use_ocr = O.available() if ocr is None else (ocr and O.available())
    toks: dict = {}

    def step(i, what):
        return progress is None or progress(i, n * 2, what) is not False
    # 1. every sheet's number and scale (the title block), its own text first
    for i, p in enumerate(pages):
        if not step(i, f"อ่านหัวกระดาษ หน้า {p.index + 1}"):
            break
        if getattr(p, "raster", False) and not use_ocr:
            continue
        tk = text_tokens(path, p.index)
        p.has_text = len(tk) >= 8
        if not p.has_text and use_ocr:
            try:
                tk = O.title_tokens(path, p.index)
            except Exception:                            # noqa: BLE001 - a page the engine cannot read
                tk = []
        else:
            toks[p.index] = tk
        code, scales = _code_scale(tk)
        p.code = code or getattr(p, "code", "")
        if scales and not p.has_text:
            p.scale = float(Counter(scales).most_common(1)[0][0])
    # 2. the sheets the values are on: structure (S-), elevations and sections, and the notes
    want = [p for p in pages if str(getattr(p, "code", "")).upper().startswith("S")]
    plans_at = [p.index for p in pages if p.floor is not None]
    after = max(plans_at, default=-1)
    want += [p for p in pages if str(getattr(p, "code", "")).upper().startswith("A") and p.index > after
             and p not in want][:8]
    if not want:                                         # no sheet numbers: the pages after the plans
        want = [p for p in pages if p.index > after and not getattr(p, "raster", False)][:30]
    for j, p in enumerate(want):
        if not step(n + int(n * j / max(1, len(want))), f"อ่านค่าในแบบ หน้า {p.index + 1} ({p.code or '—'})"):
            break
        if p.index in toks and getattr(p, "has_text", False):
            continue
        if use_ocr:
            try:
                toks[p.index] = O.page_tokens(path, p.index, 3.0)
            except Exception:                            # noqa: BLE001
                toks[p.index] = []
    code_of = {p.index: str(getattr(p, "code", "")).upper() for p in pages}
    return parse(toks, code_of)


def parse(toks: dict, code_of: dict | None = None) -> dict:
    """The values from the pages' tokens {page index: [(x0, y0, x1, y1, text, conf)]}."""
    code_of = code_of or {}
    found: dict = {}

    def put(key, value, idx, text, weight=1.0):
        old = found.get(key)
        if old is None or weight > old.get("_w", 0):
            found[key] = {"value": value, "page": idx + 1, "text": str(text)[:140], "_w": weight}
    foot = Counter()
    foot_at: dict = {}
    foot_pos: dict = {}                                  # page → [(x, y on the page, w, l)]: each label's place
    levels = Counter()
    for idx, tk in toks.items():
        page_levels = []
        for x0, y0, x1, y1, t, _c in tk:
            u = _norm(t)
            U = u.upper()
            for m in _FOOT.finditer(U):
                w, l_ = float(m.group(1)), float(m.group(2))
                if 0.4 <= w <= 4.0 and 0.4 <= l_ <= 4.0:
                    foot[(w, l_)] += 1
                    foot_at.setdefault((w, l_), Counter())[(idx, u)] += 1
                    foot_pos.setdefault(idx, []).append(((x0 + x1) / 2, (y0 + y1) / 2, w, l_))
            # piles: «I-0.18x0.18x6.00», «เข็ม … 0.15 ม. … 6.00 ม.», «ø0.25 … 12.00»
            m = re.search(r"I\s*-?\s*(0\.\d{2})\s*x\s*0\.\d{2}\s*x\s*(\d{1,2}\.\d{2})", U)
            if m:
                put("pile_b", float(m.group(1)), idx, u, 3)
                put("pile_len", float(m.group(2)), idx, u, 3)
            elif re.search(r"เข็ม|PILE|\(3\.1\.1\)|[øΦ]", U) or code_of.get(idx, "").endswith("-01"):
                nums = [float(v) for v in re.findall(r"(\d{1,2}\.\d{2})", U)]
                b_ = [v for v in nums if 0.12 <= v <= 0.40]
                L_ = [v for v in nums if 3.0 <= v <= 30.0]
                if b_ and L_ and nums.index(b_[0]) < nums.index(L_[-1]):
                    w8 = 2 if re.search(r"เข็ม|PILE|\(3\.1\.1\)", U) else 1
                    put("pile_b", b_[0], idx, u, w8)
                    put("pile_len", L_[-1], idx, u, w8)
            m = re.search(r"F\s*C\s*'?\s*=\s*(\d{3})", U.replace(" ", " "))
            if m and 100 <= int(m.group(1)) <= 500:
                put("fc", float(m.group(1)), idx, u, 2)
            m = re.search(r"SD\s*-?\s*(30|40|50)", U)
            if m:
                put("fy", float(m.group(1)) * 100.0, idx, u, 2)
            m = re.search(r"(\d{2})\s*°", U) or re.search(r"(\d{2})\s*(?:องศา|DEG)", U)
            if m and 10 <= int(m.group(1)) <= 60:
                put("pitch", float(m.group(1)), idx, u)
            m = re.search(r"\bS\s*-?\s*1\b.*?(?:T|หนา)\s*=?\s*(0\.\d{2})", U) or \
                re.search(r"(?:SLAB|พื้น).*?(?:T|หนา)\s*=?\s*(0\.\d{2})", U)
            if m and 0.06 <= float(m.group(1)) <= 0.35:
                put("slab_t", float(m.group(1)), idx, u, 2)
            for lv in _LEVEL.finditer(u):
                page_levels.append(float(lv.group(1)))
        if len(page_levels) >= 3:                       # an elevation / section: its levels
            for v in set(page_levels):
                levels[v] += 1
        # ข1: a footing's own section («F0.60x0.60  1:20»): its thickness is the dimension written up the
        # side of the footing (a tall box), left of and above the title
        for x0, y0, x1, y1, t, _c in tk:
            fm = _FOOT.search(_norm(t).upper())
            if not fm:
                continue
            cy = (y0 + y1) / 2
            if not any(_SCALE.search(_norm(q[4]).replace(" ", "")) and 0 < q[0] - x1 < 60
                       and abs((q[1] + q[3]) / 2 - cy) < 8 for q in tk):
                continue
            cx = (x0 + x1) / 2
            best = None
            for q in tk:                                 # written up the side or across, left of the footing
                dm = re.fullmatch(r"\W*(\d\.\d{2})\W*", _norm(q[4]))
                if not dm:
                    continue
                v = float(dm.group(1))
                qx, qy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
                if 0.15 <= v <= 1.20 and x0 - 220 <= qx <= x0 + 10 and -260 <= qy - cy <= -10:
                    d = abs(qx - cx) + abs(qy - cy)
                    if best is None or d < best[0]:
                        best = (d, v)
            if best:
                sz = (float(fm.group(1)), float(fm.group(2)))
                found.setdefault("footing_t_by", {"value": {}, "page": idx + 1, "text": ""})["value"][sz] = best[1]
        # the sections: a mark titled with its scale («B1  1:20») under its drawing; the width written
        # across the top of the drawing, the depth written up its side (a tall box)
        for x0, y0, x1, y1, t, _c in tk:
            m = _MARK.match(_norm(t).upper().replace(" ", ""))
            if not m:
                continue
            cy = (y0 + y1) / 2
            if not any(_SCALE.search(_norm(q[4]).replace(" ", "")) and 0 < q[0] - x1 < 60 and abs((q[1] + q[3]) / 2 - cy) < 8
                       for q in tk):
                continue
            kind, num = m.group(1).upper(), int(m.group(2))
            cx = (x0 + x1) / 2
            wide, tall = [], []
            for q in tk:
                dm = _DIM.match(_norm(q[4]).lstrip("LlkK+ ").rstrip("* ")) or _DIM.match(_norm(q[4]))
                if not dm:
                    continue
                v = float(dm.group(1))
                qx, qy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
                if not (0.10 <= v <= 1.20 and abs(qx - cx) <= 70 and -160 <= qy - cy <= -15):
                    continue
                d = abs(qx - cx) + abs(qy - cy) * 0.3
                (tall if (q[3] - q[1]) > 1.2 * (q[2] - q[0]) else wide).append((d, v))
            if not wide or not tall:
                continue
            b_, h_ = min(wide)[1], min(tall)[1]
            if kind == "C":
                put("col", b_, idx, f"{kind}{num} {b_:.2f}×{h_:.2f}", 2 if num == 1 else 1)
                continue
            if h_ <= b_ or h_ > 1.0:
                continue
            key = {"GB": "gb", "RB": "rb", "B": "b"}.get(kind)
            if key:
                found.setdefault("sections", {"value": [], "page": idx + 1, "text": ""})["value"].append(
                    (f"{kind}{num}", b_, h_, idx + 1))
                put(key, f"{b_ * 100:g}×{h_ * 100:g}", idx, f"{kind}{num} {b_:.2f}×{h_:.2f}", 2 if num == 1 else 1)
    if foot:
        (w, l_), k = foot.most_common(1)[0]
        by_page = Counter()
        for (i_, _u), c_ in foot_at[(w, l_)].items():
            by_page[i_] += c_
        idx = by_page.most_common(1)[0][0]
        sizes = ", ".join(f"{a:.2f}×{b:.2f}" for (a, b), _n in sorted(foot.items()))
        put("footing_wl", (w, l_), idx, f"ใช้มากที่สุด {w:.2f}×{l_:.2f} ({k} จุด) · ทุกขนาด: {sizes}", 3)
        if len(foot) > 1:
            found["footing_sizes"] = {"value": sorted(foot), "page": idx + 1, "text": sizes}
            # ข4: each size where it is on the footing plan (mapped to the columns by the importer)
            found["footing_at"] = {"value": list(foot_pos.get(idx, [])), "page": idx + 1,
                                   "text": f"{len(foot_pos.get(idx, []))} ตำแหน่ง"}
    if found.get("footing_t_by"):
        by = found["footing_t_by"]["value"]
        main = found.get("footing_wl", {}).get("value")
        t_ = by.get(tuple(main)) if main else Counter(by.values()).most_common(1)[0][0]
        found["footing_t_by"]["text"] = ", ".join(f"F{a:.2f}x{b:.2f} หนา {v:.2f}" for (a, b), v in sorted(by.items()))
        if t_:                                           # only the size it was read for (a big one is thicker)
            put("footing_t", t_, found["footing_t_by"]["page"] - 1, found["footing_t_by"]["text"], 2)
    if levels:
        lv = sorted(levels)
        lift = [v for v in lv if 0.15 <= v <= 1.50]
        if lift:
            f1 = max(lift, key=lambda v: (levels[v], -v))
            put("floor_lift", f1, -1, f"ระดับพื้นชั้น 1 +{f1:.2f}")
            up = [v for v in lv if f1 + 2.4 <= v <= f1 + 4.6]
            if up:
                f2 = min(up)
                put("floor_h", round(f2 - f1, 2), -1, f"พื้นชั้น 2 +{f2:.2f} − ชั้น 1 +{f1:.2f}")
        found["levels"] = {"value": lv, "page": 0, "text": ", ".join(f"+{v:.2f}" for v in lv[:12])}
    if "pile_b" in found:
        found["foundation"] = {"value": "pile", "page": found["pile_b"]["page"], "text": "มีเสาเข็มในแบบ"}
    if "sections" in found:
        found["sections"]["text"] = " · ".join(f"{m} {b:.2f}×{h:.2f}" for m, b, h, _p in found["sections"]["value"])
    for v in found.values():
        v.pop("_w", None)
    return found


def to_spec(found: dict, spec: dict) -> dict:
    """The tab's values with what was read put in (footing thickness kept from ``spec``)."""
    out = dict(spec)
    for k in ("pitch", "floor_h", "floor_lift", "slab_t", "col", "pile_b", "pile_len"):
        if k in found:
            out[k] = found[k]["value"]
    for k in ("b", "gb", "rb", "foundation"):
        if k in found:
            out[k] = found[k]["value"]
    if "footing_wl" in found:
        w, l_ = found["footing_wl"]["value"]
        t = re.findall(r"\d+(?:\.\d+)?", str(spec.get("footing") or ""))
        tt = t[2] if len(t) >= 3 else "30"
        if "footing_t" in found:                         # ข1: the thickness from the footing's own section
            tt = f"{found['footing_t']['value'] * 100:g}"
        out["footing"] = f"{w * 100:g}×{l_ * 100:g}×{tt}"
    return out
