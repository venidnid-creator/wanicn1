# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ (owner, 2 Dec): behind every plan of the set a page «รายการวัสดุที่
ถอดได้ — <the plan>» — what the program took off for the things on that plan: every mark (คาน กี่เบอร์ แต่ละเบอร์
จำนวน ยาวรวม คอนกรีต ไม้แบบ เหล็ก), then the BOQ lines of those works with their quantities and the total,
the lines still without a price marked — so the user sees what is there, what is missing and what to add.

One source: the take-off (R.takeoff, Q.compute) the BOQ itself prints.
"""
from __future__ import annotations

import math

#: a plan → the BOQ groups its works fall in
PLAN_GROUPS = (("แปลนฐานราก", ("earth", "column")),
               ("แปลนคาน", ("beam", "rebar")),
               ("แปลนโครงหลังคา", ("roof",)),
               ("แปลนหลังคา", ("roof",)),
               ("แปลนพื้น", ("slab", "wall", "opening", "finish", "stair")),
               ("แปลนระบบสุขาภิบาล", ("sanitary", "plumbing")),
               ("แปลนไฟฟ้า", ("electric",)),
               ("แปลนเต้ารับ", ("electric",)))


def groups_of(title: str) -> tuple:
    for word, gs in PLAN_GROUPS:
        if title.startswith(word):
            return gs
    return ()


def _level_of(title: str, n: int):
    """The beam level a «แปลนคาน…» sheet draws."""
    if "คอดิน" in title:
        return 0
    if "หลังคา" in title:
        return n
    for k in range(2, n + 1):
        if f"ชั้น {k}" in title:
            return k - 1
    return None


def _floor_of(title: str):
    import re
    m = re.search(r"ชั้น (\d+)", title)
    return int(m.group(1)) - 1 if m else None


class Cache:
    """The take-off once for the whole set."""

    def __init__(self, data, E):
        from core import wanic_quantities as Q
        from core import wanic_rc as R
        self.data, self.E = data, E
        self.tk = R.takeoff(E)
        self.q = Q.compute(data)


def page(sh, cache, title):
    """Draw the take-off page of the plan ``title``."""
    from core import wanic_drawings as D
    from core import wanic_quantities as Q
    E, tk, q = cache.E, cache.tk, cache.q
    lib = E["lib"]
    x0, y0, x1, y1 = D.drawing_area()
    sh.scale = "-"
    y = y1 - 6
    sh.text((x0 + 4, y), f"รายการวัสดุที่โปรแกรมถอดได้จาก «{title}»", 4.0, "left", "text", True)
    y -= 6
    sh.text((x0 + 4, y), "ใช้ตรวจว่ารายการใดถอดได้แล้ว รายการใดยังขาด และจะเพิ่มรายการใดได้อีก "
                         "(ปริมาณเดียวกับ BOQ และรายการคำนวณ · เพิ่มรายการเองได้ที่ «BOQ ▸ เพิ่มรายการ»)", 2.3)
    y -= 8
    W = x1 - x0 - 8
    rows = []
    gs = groups_of(title)
    n = E["n"]
    # 1. every mark on this plan
    if title.startswith("แปลนคาน"):
        lvl = _level_of(title, n)
        by = {}
        for e in E["beams"]:
            if lvl is not None and e["level"] != lvl:
                continue
            L = math.hypot(e["p1"][0] - e["p0"][0], e["p1"][1] - e["p0"][1])
            r = by.setdefault(e["mark"], [0, 0.0])
            r[0] += 1
            r[1] += L
        for mk, (cnt, L) in sorted(by.items()):
            sp = lib.get(mk, {})
            b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
            rows.append((mk, f"{b:g}×{h:g} ม.", f"{cnt}", f"{L:,.2f}", f"{b * h * L:,.3f}",
                         f"{(b + 2 * h) * L:,.2f}", f"{(tk['by_mark'].get(mk) or {}).get('kg', 0.0):,.1f}",
                         f"บน {sp.get('top', '-')} · ล่าง {sp.get('bot', '-')} · ปลอก {sp.get('stir', '-')}"))
        head = "คาน (แต่ละเบอร์)"
    elif title.startswith("แปลนฐานราก"):
        by = {}
        for f in E["footings"]:
            by[f["mark"]] = by.get(f["mark"], 0) + 1
        for s_ in E["stumps"]:
            by[s_["mark"]] = by.get(s_["mark"], 0) + 1
        for mk, cnt in sorted(by.items()):
            sp = lib.get(mk, {})
            rec = tk["by_mark"].get(mk) or {}
            size = f"{float(sp.get('w', sp.get('b', 0))):g}×{float(sp.get('l', sp.get('w', sp.get('h', 0)))):g}" \
                   + (f"×{float(sp['t']):g}" if "t" in sp else "") + " ม."
            rows.append((mk, size, f"{cnt}", "-", f"{rec.get('concrete', 0.0):,.3f}", "-", f"{rec.get('kg', 0.0):,.1f}",
                         str(sp.get("bars") or sp.get("main") or "-")))
        head = "ฐานราก / ตอม่อ (แต่ละเบอร์)"
    elif title.startswith("แปลนพื้น"):
        k = _floor_of(title) or 0
        for sl in (s_ for s_ in E["slabs"] if s_["floor"] == k):
            rm = sl["room"]
            a = float(rm["w"]) * float(rm["d"])
            sp = lib.get(sl["mark"], {})
            rows.append((sl["mark"], str(rm.get("name") or ""), f"{float(rm['w']):g}×{float(rm['d']):g}", f"{a:,.2f}",
                         f"{a * float(sp.get('t', 0.1)):,.3f}", "-", "-", str(sp.get("bars") or "-")))
        head = "พื้น / ห้อง (แต่ละห้อง)"
    else:
        head = ""
    if rows:
        sh.text((x0 + 4, y), "1. " + head, 3.0, "left", "text", True)
        y -= 3
        cols = [("เบอร์", 18, "center"), ("ขนาด / ห้อง", 34, "center"), ("จำนวน", 16, "center"),
                ("ยาวรวม (ม.) / พื้นที่", 26, "right"), ("คอนกรีต (ลบ.ม.)", 24, "right"),
                ("ไม้แบบ (ตร.ม.)", 22, "right"), ("เหล็ก (กก.)", 20, "right"),
                ("เหล็กเสริม", max(W - 160, 40), "left")]
        y = D.table(sh, x0 + 4, y, cols, rows, 2.0, 5.0, 6.0) - 6
    # 2. the BOQ lines of these works
    lines = [ln for ln in q["lines"] if ln["group"] in gs]
    if title.startswith("แปลนคาน"):                        # this level's beams (and the free ones)
        lvl = _level_of(title, n)
        word = "คอดิน" if lvl == 0 else "หลังคา" if lvl == n else None

        def mine(ln):
            dsc = ln["desc"]
            if ln["group"] != "beam" or "อิสระ" in dsc:
                return True
            if word:
                return word in dsc
            return "คอดิน" not in dsc and "หลังคา" not in dsc
        lines = [ln for ln in lines if mine(ln)]
    if lines:
        sh.text((x0 + 4, y), f"{'2' if rows else '1'}. รายการในบัญชีปริมาณงาน (BOQ) ของงานในแปลนนี้", 3.0, "left",
                "text", True)
        y -= 3
        cols = [("ลำดับ", 12, "center"), ("รายการ", 130, "left"), ("ปริมาณ", 24, "right"), ("หน่วย", 16, "center"),
                ("ที่มาของปริมาณ", max(W - 222, 40), "left"), ("ราคา", 40, "left")]
        body = []
        for i, ln in enumerate(lines, 1):
            miss = "ยังไม่มีราคา: " + ", ".join(ln.get("missing") or []) if ln.get("missing") else "มีราคาครบ"
            dsc = ln["desc"] + (" (รวมทั้งอาคาร)" if ln["group"] == "rebar" else "")
            body.append((str(i), dsc[:70], f"{ln['qty']:,.2f}", ln["unit"], str(ln.get("basis") or "")[:60],
                         miss))
        room = int(max((y - y0 - 20) / 5.0, 3))
        if len(body) > room:
            body = body[:room - 1] + [("…", f"และอีก {len(body) - room + 1} รายการ — ดูใน BOQ", "", "", "", "")]
        y = D.table(sh, x0 + 4, y, cols, body, 1.9, 5.0, 6.0) - 5
        tot = sum(ln["total"] for ln in lines)
        nmiss = sum(1 for ln in lines if ln.get("missing"))
        sh.text((x0 + 4, y), f"รวม {len(lines)} รายการ · เป็นเงิน {tot:,.2f} บาท (ตามราคาที่มีในโปรแกรม) · "
                             f"ยังไม่มีราคา {nmiss} รายการ", 2.6, "left", "text", True)
        y -= 6
    sh.text((x0 + 4, max(y, y0 + 10)), "หมายเหตุ: ปริมาณเหล็กรวมเผื่อ 5 % ตามหลักเกณฑ์ · หมวดงานตามหลักเกณฑ์ "
                                       "กรมบัญชีกลาง 2569 · " + ", ".join(Q.GROUP_TH.get(g, g) for g in gs), 2.0)
