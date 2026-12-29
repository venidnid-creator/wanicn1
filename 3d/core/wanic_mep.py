# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The building services a house of these rooms needs, laid out by rule
of thumb from the standards, for หมวด 1, 11–15 of the BOQ and the 3D:

* ไฟฟ้า (วสท. 2001 มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย): ดวงโคม 1 ชุด
  ต่อพื้นที่ไม่เกิน 9 ตร.ม. (ห้องน้ำ/ทางเดิน 1 ชุด), เต้ารับตามชนิดห้อง,
  สวิตช์ตามประตู, วงจรย่อยแสงสว่างไม่เกิน 10 จุด เต้ารับไม่เกิน 8 จุดต่อวงจร
  (เบรกเกอร์ 16/20 A), เครื่องปรับอากาศและเครื่องทำน้ำอุ่นแยกวงจร, สายดิน
* ปรับอากาศ: ห้องนอน 800 BTU/ตร.ม. ห้องนั่งเล่น/รับแขก 900 BTU/ตร.ม. ปัดขึ้น
  เป็นขนาดมาตรฐาน; คอยล์เย็นสูงจากพื้นไม่น้อยกว่า 2.00 ม. ห่างฝ้าไม่น้อยกว่า
  15 ซม.; คอยล์ร้อนห่างผนัง 30 ซม. บนแท่น ค.ส.ล.; ท่อน้ำยา 4 ม. ต่อชุด
* สุขาภิบาล (มยผ. 1201 / กฎกระทรวงสุขลักษณะอาคาร): ท่อประปา PVC ½" ต่อ
  สุขภัณฑ์, ท่อน้ำทิ้ง 2" ท่อโสโครก 4", ท่ออากาศ, ฟลอร์เดรนทุกห้องน้ำ,
  มาตรวัดน้ำ, ถังบำบัดน้ำเสียสำเร็จรูปตามจำนวนผู้อยู่อาศัย (ห้องนอนละ 2 คน),
  บ่อดักไขมันห้องครัว
* ภายนอก: ท่อระบายน้ำรอบอาคารพร้อมบ่อพักที่มุมและทุก ~10 ม. ทางเท้า ค.ส.ล. รอบอาคาร
* เตรียมพื้นที่ / อื่นๆ: ปรับพื้นที่ วางผังอาคาร ป้ายโครงการ ทำความสะอาด

Prices are the province's (the BOQ price list) — names here are the keys
the user fills; labour is ว480 where the list has it.
"""
from __future__ import annotations

import math

from core import wanic_catalog as CAT

AC_SIZES = (9000, 12000, 15000, 18000, 24000, 30000, 36000)
AC_BTU_M2 = {"bed": 800, "living": 900}
LIGHT_M2 = 9.0
#: ชนิดห้อง → (ดวงโคมขั้นต่ำ, เต้ารับ, พัดลมระบายอากาศ, ทีวี, แอร์)
ROOM_KINDS = {
    "bed": (1, 3, 0, 1, True),
    "living": (2, 4, 0, 1, True),
    "kitchen": (1, 4, 1, 0, False),
    "wet": (1, 1, 1, 0, False),
    "work": (1, 4, 0, 0, False),
    "pass": (1, 1, 0, 0, False),
    "other": (1, 2, 0, 0, False),
}
WORDS = (("wet", ("ห้องน้ำ", "ส้วม", "สุขา", "อาบน้ำ", "wc", "toilet", "bath")),
         ("bed", ("ห้องนอน", "นอน", "bed")),
         # «โถงทางเดิน» is a walkway, not a living room: no air conditioner on a corridor (DPT-374 had 12)
         ("pass", ("ทางเดิน", "โถงบันได")),
         ("living", ("นั่งเล่น", "รับแขก", "โถง", "living", "ห้องรวม", "พักผ่อน")),
         ("kitchen", ("ครัว", "kitchen", "ซักล้าง")),
         ("work", ("ทำงาน", "สำนักงาน", "office", "ประชุม")),
         ("pass", ("ทางเดิน", "ระเบียง", "ชาน", "บันได", "ที่จอดรถ")))


#: the most between two manholes on the drain round the building (owner 20 Dec «บ่อพักประมาณ 10 ม. ต่อบ่อ»)
PIT_SP = 10.0


def room_kind(room) -> str:
    name = str((room or {}).get("name") or "").lower()
    for kind, words in WORDS:
        if any(w in name for w in words):
            return kind
    return "other"


def ac_size(area: float, kind: str) -> int:
    need = area * AC_BTU_M2.get(kind, 800)
    for b in AC_SIZES:
        if b >= need:
            return b
    return AC_SIZES[-1]


#: wire sizes (ตร.มม.) offered for a dedicated circuit, and the breaker each needs
WIRES = {2.5: "1P 16 A", 4: "1P 20 A", 6: "1P 32 A", 10: "1P 40 A"}
HEATER_W = 4500                       # a water heater, watts


def ac_wire(btu: int) -> float:
    """A split AC's own circuit (วสท. 2001): THW 4 ตร.มม. on 20 A up to
    24,000 BTU, THW 6 on 32 A above."""
    return 4 if btu <= 24000 else 6


def heater_wire(watts: float) -> float:
    """A water heater's circuit: up to 6,000 W → THW 6 on 32 A, above THW 10
    on 40 A."""
    return 6 if watts <= 6000 else 10


def plan(data, E=None) -> list:
    """One dict per room: what services it gets and where the AC goes."""
    from core import wanic_building as B
    E = E or B.elements(data)
    s = E["settings"]
    out = []
    for e in B.room_slabs(E):
        rm, k = e["room"], e["floor"]
        kind = room_kind(rm)
        w, d = float(rm["w"]), float(rm["d"])
        area = w * d
        lmin, outl, fan, tv, ac = ROOM_KINDS[kind]
        lights = 1 if kind in ("wet", "pass") and area <= 12 else \
            max(lmin, int(math.ceil(area / LIGHT_M2 - 1e-9)))
        outlets = outl + (int((area - 12) // 10) if area > 12 and kind != "wet" else 0)
        doors = sum(1 for op in E["openings"] if op["floor"] == k and
                    op["type"] != "window" and
                    B._on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06))
        rec = {"room": rm, "floor": k, "kind": kind, "area": area,
               "lights": lights, "outlets": outlets, "switches": max(doors, 1),
               "fan": fan, "tv": tv, "ac": 0, "heater": kind == "wet",
               "ac_wall": None}
        if ac and s.get("mep", True):
            rec["ac"] = ac_size(area, kind)
            rec["ac_wall"] = _ac_wall(E, rm, k)
        rec["auto"] = {k_: rec[k_] for k_ in ("lights", "outlets", "switches", "tv", "fan", "ac", "heater")}
        # the room's own choices (งานระบบรายห้อง) over the automatic ones
        own = rm.get("mep") or {}
        for k_ in ("lights", "outlets", "switches", "tv", "fan", "ac"):
            if own.get(k_) is not None:
                rec[k_] = max(int(own[k_]), 0)
        if own.get("heater") is not None:
            rec["heater"] = bool(own["heater"])
        if rec["ac"] and rec["ac_wall"] is None and s.get("mep", True):
            rec["ac_wall"] = _ac_wall(E, rm, k)
        rec["heater_w"] = float(own.get("heater_w") or HEATER_W)
        rec["ac_wire"] = float(own.get("ac_wire") or ac_wire(rec["ac"])) if rec["ac"] else 0.0
        rec["heater_wire"] = float(own.get("heater_wire") or heater_wire(rec["heater_w"])) if rec["heater"] else 0.0
        rec["own"] = {k_: v for k_, v in own.items() if v is not None}
        # the points placed on the drawing (data floors[k]["elec"]) are the room's, as many as placed
        placed = placed_in(E, rm, k)
        if placed:
            rec["placed"] = placed
            for kind_, key_ in (("light", "lights"), ("switch", "switches"), ("outlet", "outlets")):
                n_ = sum(1 for el in placed if el["type"] == kind_)
                if n_:                                   # a kind placed: as placed; a kind not: automatic
                    rec[key_] = n_
            acs = [el for el in placed if el["type"] == "ac"]
            if acs:
                rec["ac"] = rec["ac"] or ac_size(area, kind if ROOM_KINDS[kind][4] else "bed")
                rec["ac_wall"] = _ac_wall_near(E, rm, k, acs[0]) or rec["ac_wall"] or _ac_wall(E, rm, k)
                rec["ac_wire"] = float(own.get("ac_wire") or ac_wire(rec["ac"]))
        out.append(rec)
    return out


#: what can be placed: label, the BOQ's word
ELEC_TYPES = {"light": "ดวงโคม", "switch": "สวิตช์", "outlet": "เต้ารับ", "ac": "เครื่องปรับอากาศ",
              "panel": "ตู้คอนซูมเมอร์"}


def placed_in(E, rm, k) -> list:
    """The electrical points placed on floor ``k`` inside the room (its grid rectangle, 5 cm round)."""
    x0, y0 = float(rm["x"]) - 0.05, float(rm["y"]) - 0.05
    x1, y1 = x0 + float(rm["w"]) + 0.10, y0 + float(rm["d"]) + 0.10
    return [e["el"] for e in E.get("elec") or [] if e["floor"] == k and
            x0 <= float(e["el"]["x"]) <= x1 and y0 <= float(e["el"]["y"]) <= y1]


def _front(wl) -> bool:
    """The wall faces the street (the front, −y): no outdoor unit there (owner 25 Dec «แอร์ต้องอยู่ด้านข้าง
    โชว์หน้าบ้าน ต้องสวย»)."""
    return bool(wl.get("exterior")) and (wl.get("out") or (0.0, 0.0))[1] < -0.5


def _ac_wall_near(E, rm, k, el):
    """The room's wall nearest the AC point placed — an exterior one whenever the room has one (owner 18 Dec
    image 431 «จัดวางห้องน้ำใหม่ครับ ต้องไม่ซ้อนกัน»: a bedroom's unit on the wall it shares with the bathroom
    put its outdoor unit in the bathroom, over the WC)."""
    from core import wanic_building as B
    best = None
    ext = any(wl["floor"] == k and wl.get("exterior")
              and B._on_edge(rm, (wl["p0"][0] + wl["p1"][0]) / 2, (wl["p0"][1] + wl["p1"][1]) / 2)
              for wl in E["walls"])
    side = any(wl["floor"] == k and wl.get("exterior") and not _front(wl)
               and B._on_edge(rm, (wl["p0"][0] + wl["p1"][0]) / 2, (wl["p0"][1] + wl["p1"][1]) / 2)
               for wl in E["walls"])
    for wl in E["walls"]:
        if wl["floor"] != k or (ext and not wl.get("exterior")):
            continue
        mx, my = (wl["p0"][0] + wl["p1"][0]) / 2, (wl["p0"][1] + wl["p1"][1]) / 2
        if not B._on_edge(rm, mx, my):
            continue
        if _front(wl) and side:
            continue
        (ax, ay), (bx, by) = wl["p0"], wl["p1"]
        L = math.hypot(bx - ax, by - ay) or 1.0
        t = max(0.0, min(1.0, ((el["x"] - ax) * (bx - ax) + (el["y"] - ay) * (by - ay)) / (L * L)))
        d_ = math.hypot(el["x"] - ax - (bx - ax) * t, el["y"] - ay - (by - ay) * t) - (0.3 if wl.get("exterior") else 0)
        if best is None or d_ < best[0]:
            best = (d_, wl)
    return best[1] if best else None


def _ac_wall(E, rm, k):
    """The exterior wall of the room the AC hangs on: its longest, and on
    it the stretch without an opening; ``(p0, p1, out)`` or ``None``."""
    best = None
    for wl in E["walls"]:
        if wl["floor"] != k or not wl.get("exterior"):
            continue
        from core import wanic_building as B
        mx, my = (wl["p0"][0] + wl["p1"][0]) / 2, (wl["p0"][1] + wl["p1"][1]) / 2
        if not B._on_edge(rm, mx, my):
            continue
        score = wl["L"] - 0.5 * len(wl["openings"]) - (100.0 if _front(wl) else 0.0)
        if best is None or score > best[0]:
            best = (score, wl)
    if best is None or _front(best[1]):
        under = _parking_side(E, rm, k)                 # the side wall under the car port roof
        if under is not None:
            return under
    return best[1] if best else None


def _parking_side(E, rm, k):
    """A wall of the room shared with a car port (open, roofed — not seen from the street): a copy of it
    that faces the car port, so the outdoor unit can hang there instead of on the front."""
    from core import wanic_building as B
    rooms = E["floors"][k]["rooms"] if k < len(E["floors"]) else []
    best = None
    for wl in E["walls"]:
        if wl["floor"] != k or wl.get("exterior"):
            continue
        (ax, ay), (bx, by) = wl["p0"], wl["p1"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        if not B._on_edge(rm, mx, my):
            continue
        L = math.hypot(bx - ax, by - ay) or 1.0
        for sg in (1.0, -1.0):
            nx, ny = sg * -(by - ay) / L, sg * (bx - ax) / L
            if B.room_at([rm], mx + nx * 0.3, my + ny * 0.3) is not None:
                continue                                 # that side is the room itself
            other = B.room_at(rooms, mx + nx * 0.3, my + ny * 0.3)
            if other is not None and B.is_parking(other) and (best is None or L > best[0]):
                best = (L, dict(wl, exterior=True, out=(round(nx, 9), round(ny, 9)), under_carport=True))
    return best[1] if best else None


def ac_along(E, wl, unit=0.84) -> float:
    """Where the indoor unit hangs on wall ``wl``: its distance from p0 — the middle of the longest
    stretch clear of every door and window (their width + 15 cm each side) and of the columns at
    the ends, the plans, the EE sheet and the 3-D one point (owner, 30 Nov: «ไม่ให้วางในทางประตู
    หรือหน้าต่าง»)."""
    from core import wanic_building as B
    p0, p1, L = wl["p0"], wl["p1"], float(wl["L"])
    half = float(E["lib"]["C1"]["b"]) / 2 + unit / 2 + 0.05
    s_ = E.get("settings") or {}
    blocked = []
    for sd, op in B._openings_on(p0, p1, wl["openings"]):
        w = B.opening_size(op, s_)[0] if hasattr(B, "opening_size") else float(op.get("w") or 0.9)
        blocked.append((sd - w / 2 - 0.15 - unit / 2, sd + w / 2 + 0.15 + unit / 2))
    free, a = [], half
    for b0, b1 in sorted(blocked):
        if b0 > a:
            free.append((a, min(b0, L - half)))
        a = max(a, b1)
    if a < L - half:
        free.append((a, L - half))
    free = [(x, y) for x, y in free if y >= x]
    if not free:
        return L / 2
    x, y = max(free, key=lambda ab: ab[1] - ab[0])
    return (x + y) / 2


def ac_point(E, wl, unit=0.84) -> tuple:
    """``ac_along`` as a plan point on the wall's grid line."""
    p0, p1, L = wl["p0"], wl["p1"], float(wl["L"]) or 1.0
    t = ac_along(E, wl, unit)
    return (p0[0] + (p1[0] - p0[0]) * t / L, p0[1] + (p1[1] - p0[1]) * t / L)


def _out_of_holes(px, py, holes, box, m=0.35) -> tuple:
    """The nearest point of the room's ceiling (``box``) at least ``m`` clear of every stair opening."""
    x0, y0, x1, y1 = box
    best = None
    for hx0, hy0, hx1, hy1 in holes:
        for qx, qy in ((hx0 - m, py), (hx1 + m, py), (px, hy0 - m), (px, hy1 + m)):
            qx = min(max(qx, x0 + 0.15), x1 - 0.15)
            qy = min(max(qy, y0 + 0.15), y1 - 0.15)
            if any(a - m + 1e-6 < qx < c + m - 1e-6 and b - m + 1e-6 < qy < d - 1e-6 + m for a, b, c, d in holes):
                continue
            dd = (qx - px) ** 2 + (qy - py) ** 2
            if best is None or dd < best[0]:
                best = (dd, qx, qy)
    return (best[1], best[2]) if best else (px, py)


def lamp_points(E, rec) -> list:
    """Where a room's ceiling lamps hang: a grid over the room, never in the stair opening above."""
    from core import wanic_building as B
    rm, k = rec["room"], rec["floor"]
    x0, y0, x1, y1 = B.room_inner(E, rm, k)
    holes = B.holes_by_floor(E).get(k + 1, [])

    def in_hole(px, py, m=0.30):
        return any(hx0 - m <= px <= hx1 + m and hy0 - m <= py <= hy1 + m for hx0, hy0, hx1, hy1 in holes)
    if any(el["type"] == "light" for el in rec.get("placed") or []):
        # placed on the drawing: where they were placed, inside the room's clear ceiling — and a lamp the
        # drawing puts over the stair opening (no ceiling there) moved to the ceiling beside it
        out = []
        for el in rec["placed"]:
            if el["type"] != "light":
                continue
            px = min(max(float(el["x"]), x0 + 0.15), x1 - 0.15)
            py = min(max(float(el["y"]), y0 + 0.15), y1 - 0.15)
            if in_hole(px, py):
                px, py = _out_of_holes(px, py, holes, (x0, y0, x1, y1))
            out.append((px, py))
        return out
    n = rec["lights"]
    cols = max(1, int(round(math.sqrt(n * (x1 - x0) / max(y1 - y0, 0.1)))))
    rows = max(1, int(math.ceil(n / cols)))
    pts = []
    placed = 0
    for j in range(rows):
        for i in range(cols):
            if placed >= n:
                break
            cx = x0 + (x1 - x0) * (i + 0.5) / cols
            cy = y0 + (y1 - y0) * (j + 0.5) / rows
            if in_hole(cx, cy):
                cands = [(x0 + (x1 - x0) * a, y0 + (y1 - y0) * b)
                         for a in (0.5, 0.2, 0.8) for b in (0.5, 0.2, 0.8)]
                free = [q for q in cands if not in_hole(*q)]
                if not free:
                    placed += 1
                    continue
                cx, cy = max(free, key=lambda q: min(
                    (max(abs(q[0] - (h[0] + h[2]) / 2) - (h[2] - h[0]) / 2,
                         abs(q[1] - (h[1] + h[3]) / 2) - (h[3] - h[1]) / 2) for h in holes)))
            pts.append((cx, cy))
            placed += 1
    return pts


def members(data, E=None):
    """3D: the AC sets (indoor unit on the wall under the ceiling, outdoor
    unit on its pad outside) and the ceiling lights."""
    from core import wanic_building as B
    E = E or B.elements(data)
    s = E["settings"]
    if not s.get("mep", True):
        return []
    out = []
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    for rec in plan(data, E):
        rm, k = rec["room"], rec["floor"]
        rname = rm.get("name") or "ห้อง"
        zc = B.soffit_z(E, rm, k) - 0.009                # the board, or the slab where there is none
        x0, y0, x1, y1 = B.room_inner(E, rm, k)
        # lights: a grid of downlights / panels on the ceiling
        n = rec["lights"]
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        lamp = {"color": (1.0, 0.97, 0.80)}
        glow = {"color": (1.0, 0.93, 0.62)}
        ring = {"color": (0.93, 0.93, 0.92)}
        big = rec["kind"] in ("bed", "living", "other") and (x1 - x0) * (y1 - y0) >= 9.0
        for cx, cy in lamp_points(E, rec):
            if big:
                # a round surface lamp: white rim, a glowing diffuser
                bx.frustum(cx, cy, 0.22, 0.22, 0.22, 0.22, zc - 0.05, zc, ring)
                bx.frustum(cx, cy, 0.19, 0.19, 0.21, 0.21, zc - 0.075, zc - 0.05, glow)
            else:
                # a downlight: a trim ring and its lit disc
                bx.frustum(cx, cy, 0.09, 0.09, 0.09, 0.09, zc - 0.006, zc, ring)
                bx.frustum(cx, cy, 0.07, 0.07, 0.07, 0.07, zc - 0.008, zc - 0.006, glow)
        _ = lamp
        g = bx.group(f"ดวงโคม LED {n} ชุด · {rname} · ชั้น {k + 1}", "structure",
                     "light", "ดวงโคม", "IfcLightFixture")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [["ชนิด", "โคมซาลาเปา LED 24 W ติดเพดาน" if big else
                                         "ดวงโคมดาวน์ไลท์ LED 9–12 W ฝังฝ้า"],
                                        ["จำนวน", f"{n} ชุด (1 ชุด/≤ 9 ตร.ม.)"],
                                        ["เต้ารับ", f"{rec['outlets']} ชุด"],
                                        ["สวิตช์", f"{rec['switches']} ชุด"],
                                        ["รายการ BOQ", "หมวด 12 งานไฟฟ้า · ว480 4.58"]]
            out.append((g, "light"))
        wl = rec["ac_wall"]
        if not rec["ac"] or wl is None:
            continue
        p0, p1, L = wl["p0"], wl["p1"], wl["L"]
        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
        ox, oy = wl["out"]
        # the inner face of the wall: the room side of the grid line
        sp = B.wall_spec(s, True)
        off = B.wall_offset(E, wl)
        inner = off - sp["t"] / 2 - sp["pi"]
        mid = ac_along(E, wl)                            # clear of the doors and windows on that wall
        u = (ux, uy)
        # wall-local: d measured towards the room = −out
        sgn = 1.0 if (-uy * -ox + ux * -oy) > 0 else -1.0
        top = zc - 0.15                                  # 15 cm under the ceiling
        bx = B._Boxes(p0, u, 0.0)
        white = {"color": (0.97, 0.97, 0.97)}
        # distance from the grid line to the room-side face, towards the room
        face = -inner
        a0, a1 = sorted((sgn * face, sgn * (face + 0.22)))
        bx.box(mid - 0.42, mid + 0.42, a0, a1, top - 0.29, top, white)
        g = bx.group(f"เครื่องปรับอากาศ {rec['ac']:,} BTU (คอยล์เย็น) · {rname}",
                     "structure", "ac", "เครื่องปรับอากาศ", "IfcUnitaryEquipment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [
                ["ชนิด", f"เครื่องปรับอากาศแยกส่วน ติดผนัง {rec['ac']:,} BTU/ชม."],
                ["ห้อง", f"{rname} {rec['area']:.1f} ตร.ม. × "
                         f"{AC_BTU_M2[rec['kind']]} BTU/ตร.ม."],
                ["ติดตั้ง", f"ใต้ฝ้า 15 ซม. สูงจากพื้น {top - 0.29 - k * E['H']:.2f} ม."],
                ["รายการ BOQ", "หมวด 13 งานปรับอากาศ · ว480 5.1 5.4 5.5 5.6"]]
            out.append((g, "ac"))
        # Outdoor unit (คอยล์ร้อน) 30 cm off the outside face, on every floor on a
        # pair of wall brackets (ขาแขวน) bolted to the wall, 0.30 m over the floor. The pipes
        # run from the indoor unit through the wall and down in a cover duct
        # (รางครอบท่อ); the indoor unit hangs on its mounting plate.
        outer = off + sp["t"] / 2 + sp["po"]
        dn, df = outer + 0.30, outer + 0.30 + 0.30          # unit's near / far face
        # never inside a room (a wall with no outside face: the unit has no place on it — the pipes go on
        # in the ceiling to the nearest outside wall, the BOQ still counts the unit)
        cxu = p0[0] + ux * mid + ox * (outer + 0.45)
        cyu = p0[1] + uy * mid + oy * (outer + 0.45)
        inside = B.room_at(E["floors"][k]["rooms"], cxu, cyu)
        if not wl.get("exterior") or (inside is not None and not (wl.get("under_carport") and B.is_parking(inside))):
            continue
        b0, b1 = sorted((-sgn * dn, -sgn * df))
        bo = B._Boxes(p0, u, 0.0)
        steel = {"color": (0.45, 0.47, 0.50)}
        rubber = {"color": (0.15, 0.15, 0.15)}
        # every floor on wall brackets (owner 20 Dec «แอร์ ตัวนอก ติดตั้งบนขาแขวนผนัง ไม่วางบนพื้น»)
        if True:
            zu = k * E["H"] + 0.30
            for sx in (mid - 0.32, mid + 0.32):
                c0_, c1_ = sorted((-sgn * outer, -sgn * (df + 0.05)))
                bo.box(sx - 0.02, sx + 0.02, c0_, c1_, zu - 0.04, zu, steel)   # arm
                w0, w1 = sorted((-sgn * outer, -sgn * (outer + 0.006)))
                bo.box(sx - 0.03, sx + 0.03, w0, w1, zu - 0.40, zu, steel)     # wall leg
                # the diagonal, as short steps from the wall up to the arm
                for t in range(8):
                    f = (t + 0.5) / 8
                    dd = outer + (df - outer) * f
                    zz = zu - 0.38 + 0.34 * f
                    e0, e1 = sorted((-sgn * (dd - 0.03), -sgn * (dd + 0.03)))
                    bo.box(sx - 0.015, sx + 0.015, e0, e1, zz - 0.02, zz + 0.02, steel)
            stand = "ขาแขวนเหล็กฉากชุบสังกะสี 2 ตัว ยึดผนังด้วยพุกเหล็ก"
        bo.box(mid - 0.40, mid + 0.40, b0, b1, zu, zu + 0.55, {"color": (0.93, 0.93, 0.92)})
        # pipe duct from the indoor unit, through the wall, down to the unit
        d0_, d1_ = sorted((-sgn * outer, -sgn * (outer + 0.06)))
        duct = {"color": (0.96, 0.96, 0.94)}
        xd = mid + 0.30 if mid + 0.30 < L - half - 0.1 else mid - 0.30
        if top - 0.29 - 0.05 > zu + 0.55:
            bo.box(xd - 0.04, xd + 0.04, d0_, d1_, zu + 0.30, top - 0.20, duct)
        g = bo.group(f"เครื่องปรับอากาศ {rec['ac']:,} BTU (คอยล์ร้อน) · {rname}",
                     "structure", "ac_out", "คอยล์ร้อน", "IfcUnitaryEquipment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [["ชนิด", "คอยล์ร้อน (Condensing Unit)"],
                                        ["ฐานรองรับ", stand],
                                        ["ระยะ", "ห่างผนัง 30 ซม. เว้นช่องระบายลมรอบเครื่อง"],
                                        ["ท่อ", "ท่อน้ำยาหุ้มฉนวนในรางครอบท่อ PVC 75×60 มม."],
                                        ["รายการ BOQ", "หมวด 13 งานปรับอากาศ"]]
            out.append((g, "ac_out"))
        # the indoor unit's mounting plate behind it
        mp = B._Boxes(p0, u, 0.0)
        a0p, a1p = sorted((sgn * face, sgn * (face + 0.004)))
        mp.box(mid - 0.38, mid + 0.38, a0p, a1p, top - 0.27, top - 0.02, steel)
        g = mp.group(f"แผ่นยึดคอยล์เย็น · {rname}", "structure", "ac_bracket",
                     "แผ่นยึดคอยล์เย็น", "IfcFastener")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [["ชนิด", "แผ่นยึดคอยล์เย็น (Mounting Plate) ยึดพุก"],
                                        ["รายการ BOQ", "หมวด 13 งานปรับอากาศ"]]
            out.append((g, "ac_bracket"))
    g = wall_lamps(B, E)
    if g is not None:
        out.append((g, "light_out"))
    out += install_members(data, E, plan(data, E))
    from core import wanic_runs as RN                    # แนวท่อ/สายตามแบบ (item 3): a kind traced replaces its own
    done = RN.traced(data)
    if done & {"supply"}:
        out = [(g, k) for g, k in out if k != "pipe_supply"]
    if done & {"drain", "soil"}:
        out = [(g, k) for g, k in out if not (k == "pipe_drain" and
                                              (("น้ำทิ้ง" in g.name and "drain" in done) or
                                               ("โสโครก" in g.name and "soil" in done)))]
    from core import wanic_wiring as WR                  # สายไฟร้อยท่อเดินลอย (ไม่สกัดผนัง)
    if "conduit" not in done:
        out += WR.members(data, E)
    out += RN.members(data, E)
    return out


def wall_lamp_points(E):
    """[(x, y, nx, ny)] — outside face points of the columns that take an
    outdoor wall lamp: one corner of a short side, every other column of
    a long one."""
    rooms = E["floors"][0]["rooms"] if E["floors"] else []
    if not rooms:
        return []
    half = float(E["lib"]["C1"]["b"]) / 2
    segs = _outline([(float(r["x"]), float(r["y"]), float(r["x"]) + float(r["w"]),
                      float(r["y"]) + float(r["d"])) for r in rooms])
    if not segs:
        return []
    nodes_ = sorted({(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"]
                     if c.get("floor", 0) == 0})
    xs = [p for a, b in segs for p in (a, b)]
    cx = sum(p[0] for p in xs) / len(xs)
    cy = sum(p[1] for p in xs) / len(xs)
    out = []
    for a, b in segs:
        L = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = uy, -ux
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if (mx + nx - cx) ** 2 + (my + ny - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2:
            nx, ny = -nx, -ny                       # outward
        on = [p for p in nodes_ if abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) < 1e-3
              and -1e-3 <= (p[0] - a[0]) * ux + (p[1] - a[1]) * uy <= L + 1e-3]
        on.sort(key=lambda p: (p[0] - a[0]) * ux + (p[1] - a[1]) * uy)
        pick = on[1:-1:2] if len(on) > 2 else on[:1]
        out += [(px + nx * half, py + ny * half, nx, ny) for px, py in pick]
    return out


def wall_lamps(B, E):
    """Outdoor wall lamps on the outside face of the columns round the
    ground floor, 2.20 m up (กันน้ำ IP65)."""
    pts = wall_lamp_points(E)
    if not pts:
        return None
    bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    metal = {"color": (0.18, 0.18, 0.20)}
    glow = {"color": (1.0, 0.90, 0.55)}
    z = 2.20
    n = 0
    for fx_, fy_, nx, ny in pts:
        bx.box(min(fx_, fx_ + nx * 0.02) - 0.05 * abs(ny), max(fx_, fx_ + nx * 0.02) + 0.05 * abs(ny),
               min(fy_, fy_ + ny * 0.02) - 0.05 * abs(nx), max(fy_, fy_ + ny * 0.02) + 0.05 * abs(nx),
               z - 0.12, z + 0.12, metal)
        lx, ly = fx_ + nx * 0.12, fy_ + ny * 0.12
        bx.box(min(fx_, lx) - 0.01 * abs(ny), max(fx_, lx) + 0.01 * abs(ny),
               min(fy_, ly) - 0.01 * abs(nx), max(fy_, ly) + 0.01 * abs(nx), z + 0.06, z + 0.08, metal)
        bx.frustum(lx, ly, 0.06, 0.06, 0.06, 0.06, z - 0.10, z + 0.06, glow)
        bx.frustum(lx, ly, 0.07, 0.07, 0.03, 0.03, z + 0.06, z + 0.10, metal)
        n += 1
    if not n:
        return None
    g = bx.group(f"โคมไฟติดผนังภายนอก {n} ชุด", "structure", "light_out", "โคมไฟภายนอก",
                 "IfcLightFixture")
    if g is not None:
        g.ext[B.EXT_KEY]["info"] = [["ชนิด", "โคมไฟติดผนังภายนอก LED 10 W กันน้ำ IP65"],
                                    ["ติดตั้ง", "ผิวนอกเสา สูง 2.20 ม. จากพื้น"],
                                    ["จำนวน", f"{n} ชุด"], ["มาตรฐาน", "วสท. 2001"],
                                    ["รายการ BOQ", "หมวด 12 งานไฟฟ้า"]]
    return g


# ---------------------------------------------------------------------------
# Where the services go, in 3D (positions by the usual installation heights)
# ---------------------------------------------------------------------------

#: ความสูงติดตั้งจากพื้น (ม.): สวิตช์ 1.20, เต้ารับ 0.30 (ห้องน้ำ/ครัว 1.20),
#: ตู้ไฟ 1.50 (ขอบล่าง), เครื่องทำน้ำอุ่น 1.50
H_SWITCH, H_OUTLET, H_OUTLET_WET, H_PANEL, H_HEATER = 1.20, 0.30, 1.20, 1.50, 1.50
COL = {"device": (0.97, 0.97, 0.95), "panel": (0.85, 0.86, 0.88),
       "plate": (0.99, 0.99, 0.98), "rocker": (0.90, 0.90, 0.89), "socket": (0.30, 0.30, 0.32),
       # PVC as it is sold: blue for water supply (ท่อฟ้า), grey for
       # drainage and soil (ท่อเทา), white for the downspouts
       "supply": (0.16, 0.42, 0.82), "drain": (0.62, 0.63, 0.64),
       "soil": (0.50, 0.51, 0.52), "downspout": (0.95, 0.95, 0.93), "tank": (0.35, 0.55, 0.40),
       "concrete": (0.78, 0.77, 0.74), "meter": (0.20, 0.30, 0.55),
       "copper": (0.80, 0.50, 0.25), "rod": (0.70, 0.45, 0.20),
       "sign": (0.95, 0.95, 0.90), "post": (0.40, 0.40, 0.42)}


def _edges(x0, y0, x1, y1):
    """The four inner wall faces of a room: (start, direction, length,
    into-the-room normal)."""
    return [((x0, y0), (1.0, 0.0), x1 - x0, (0.0, 1.0)),
            ((x1, y1), (-1.0, 0.0), x1 - x0, (0.0, -1.0)),
            ((x0, y1), (0.0, -1.0), y1 - y0, (1.0, 0.0)),
            ((x1, y0), (0.0, 1.0), y1 - y0, (-1.0, 0.0))]


def _box(B, name, kind, boxes, info=None, ifc="IfcFlowTerminal"):
    """One group of axis-aligned boxes [(x0, y0, z0, x1, y1, z1, colour)]."""
    bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    for x0, y0, z0, x1, y1, z1, c in boxes:
        bx.box(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1),
               min(z0, z1), max(z0, z1), {"color": COL.get(c, c) if isinstance(c, str) else c})
    g = bx.group(name, "structure", kind, name, ifc)
    if g is not None and info:
        g.ext[B.EXT_KEY]["info"] = [[str(k), str(v)] for k, v in info]
    return g


def _run(a, b, z0, z1, r, c):
    """A straight pipe/conduit from plan point a to b (axis-aligned legs)
    at heights z0→z1, as boxes of half-size r."""
    out = []
    (ax, ay), (bx_, by) = a, b
    if abs(ax - bx_) > 1e-6:
        out.append((ax, ay - r, z0 - r, bx_, ay + r, z0 + r, c))
    if abs(ay - by) > 1e-6:
        out.append((bx_ - r, ay, z0 - r, bx_ + r, by, z0 + r, c))
    if abs(z1 - z0) > 1e-6:
        out.append((bx_ - r, by - r, z0, bx_ + r, by + r, z1, c))
    return out


SOIL_TYPES = ("WC1", "WC2", "UR")
GREY_TYPES = ("LV", "LV2", "SH", "RSH", "BT", "BT2", "FD", "SK1", "SK2")
SLOPE = 0.01                          # 1:100


def _sloped(points, z0, slope=SLOPE):
    """A run through plan ``points`` starting at height z0, falling
    ``slope`` per metre: [((x, y, z), (x, y, z))…] legs."""
    legs, z = [], z0
    for a, b in zip(points, points[1:]):
        L = math.dist(a, b)
        if L < 1e-6:
            continue
        z1 = z - L * slope
        legs.append(((a[0], a[1], z), (b[0], b[1], z1)))
        z = z1
    return legs, z


#: fittings that take cold water
SUPPLY_TYPES = ("WC1", "WC2", "UR", "LV", "LV2", "SH", "RSH", "BT", "BT2", "SP", "SK1", "SK2")


def _seg_dist(px, py, a, b) -> float:
    ax, ay = a[0], a[1]
    dx, dy = b[0] - ax, b[1] - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


#: a pipe standing up through a storey hugs a wall (owner 22 Dec «ท่อปะปา และท่อน้ำทิ้งให้วางแนวทางเดินใหม่ …
#: ไม่ขวางทางเดิน และห้องใช้สอย»): its centre this far from the wall's centre line, never farther than
#: WALL_HUG_MAX from a wall on any storey it passes, clear of the doors, the stair and the columns
WALL_HUG = 0.14
WALL_HUG_MAX = 0.26


def wall_spot(E, x, y, floors, reach=6.0):
    """(x, y) nearest (x, y) — by the square path a pipe would take — where a vertical pipe through every
    storey in ``floors`` stands against a wall of each: not in a doorway, a stair opening or flight, nor
    on a column. None when there is no such spot within ``reach``."""
    from core import wanic_building as B
    s = E["settings"]
    floors = sorted(set(floors))
    if not floors:
        return None
    walls = {k: [w for w in E["walls"] if w["floor"] == k] for k in floors}
    doors = [(float(o["op"]["x"]), float(o["op"]["y"]), float(o.get("w") or 0.9) / 2 + 0.15)
             for o in E["openings"] if o["floor"] in floors and o["type"] != "window"]
    boxes = []
    for e in E.get("stairs") or []:
        try:
            if e["floor"] + 1 in floors or e["floor"] in floors:
                boxes.append(B.stair_hole(e["st"], s))
        except Exception:                             # noqa: BLE001
            pass
    half_c = float(E["lib"]["C1"]["b"]) / 2 + 0.07
    cols = [(c["x"], c["y"]) for c in E["columns"] if c.get("floor", 0) in floors]
    cands = []
    for w in walls[floors[0]]:
        (ax, ay), (bx, by) = w["p0"], w["p1"]
        L = math.hypot(bx - ax, by - ay)
        if L < 0.3 or _seg_dist(x, y, w["p0"], w["p1"]) > reach:
            continue
        ux, uy = (bx - ax) / L, (by - ay) / L
        n_ = int(L / 0.10)
        for i in range(1, n_):
            t = i * 0.10
            for sd in (1, -1):
                px, py = ax + ux * t - uy * WALL_HUG * sd, ay + uy * t + ux * WALL_HUG * sd
                cands.append((abs(px - x) + abs(py - y), px, py))
    cands.sort()
    for _d, px, py in cands:
        if any(math.hypot(px - dx_, py - dy_) < r_ for dx_, dy_, r_ in doors):
            continue
        if any(x0 - 0.05 < px < x1 + 0.05 and y0 - 0.05 < py < y1 + 0.05 for x0, y0, x1, y1 in boxes):
            continue
        if any(abs(px - cx) < half_c + 0.05 and abs(py - cy) < half_c + 0.05 for cx, cy in cols):
            continue
        ok = True
        for k in floors:
            ds = [_seg_dist(px, py, w["p0"], w["p1"]) for w in walls[k]]
            if not ds or min(ds) > WALL_HUG_MAX or min(ds) < WALL_HUG - 0.03:
                ok = False
                break
        if ok:
            return (px, py)
    return None


def square_path(a, b, z) -> list:
    """Legs from a to b at height z along x then y — straight runs, no diagonal across a room."""
    pts = [(a[0], a[1], z), (b[0], a[1], z), (b[0], b[1], z)]
    return [(p_, q_) for p_, q_ in zip(pts, pts[1:]) if math.dist(p_, q_) > 1e-3]


def supply_routes(risers, box, half_c, d_off, z_sup, gl):
    """The cold-water system: the meter at the front corner with a stub
    waiting for the public main, the service pipe 0.30 m under the ground
    to the building, up into the crawl space under the ground beams, a
    trunk along the front, a branch to each line of risers and a riser up
    to every fitting/tap. {"legs": [((x,y,z),(x,y,z))…], "meter", "stub"}"""
    X0, Y0, X1, Y1 = box
    meter = (X0 - half_c - d_off - 0.8, Y0 - half_c - d_off - 0.8)
    stub = (meter[0] - 1.0, meter[1])
    zg = gl - 0.30
    legs = [((stub[0], stub[1], zg), (meter[0], meter[1], zg))]
    if not risers:
        return {"legs": legs, "meter": meter, "stub": stub}
    yt = Y0 + 0.45                                    # the trunk, inside the front
    entry_out = (meter[0], Y0 - half_c - 0.35)
    legs += [((meter[0], meter[1], zg), (entry_out[0], entry_out[1], zg)),
             ((entry_out[0], entry_out[1], zg), (entry_out[0], entry_out[1], z_sup)),
             ((entry_out[0], entry_out[1], z_sup), (entry_out[0], yt, z_sup))]
    front = [r for r in risers if r[1] < Y0 - 0.01]
    rest = [r for r in risers if r not in front]
    xs = sorted({round(r[0], 2) for r in rest})
    if xs:
        x_lo, x_hi = min(xs[0], entry_out[0]), max(xs[-1], entry_out[0])
        legs.append(((x_lo, yt, z_sup), (x_hi, yt, z_sup)))
    for x in xs:
        col = [r for r in rest if abs(round(r[0], 2) - x) < 1e-6]
        ys = sorted({r[1] for r in col} | {yt})
        for ya, yb in zip(ys, ys[1:]):
            if yb - ya > 1e-3:
                legs.append(((x, ya, z_sup), (x, yb, z_sup)))
        for r in col:
            legs.append(((x, r[1], z_sup), (x, r[1], r[2])))
    for r in front:
        # a tap on the front wall: under the ground from the entry, then up
        legs += [((entry_out[0], entry_out[1], zg), (r[0], entry_out[1], zg)),
                 ((r[0], entry_out[1], zg), (r[0], r[1], zg)),
                 ((r[0], r[1], zg), (r[0], r[1], r[2]))]
    legs = [(a, b) for a, b in legs if math.dist(a, b) > 1e-3]
    return {"legs": legs, "meter": meter, "stub": stub}


def _split_at_joints(legs):
    """Split a leg wherever another leg ends on it (a tee's branch), so
    every joint is a joint of leg ends."""
    pts = [p_ for a, b in legs for p_ in (a, b)]
    out = []
    for a, b in legs:
        L = math.dist(a, b)
        if L < 1e-6:
            continue
        d = [(b[i] - a[i]) / L for i in range(3)]
        ts = []
        for p_ in pts:
            t = sum((p_[i] - a[i]) * d[i] for i in range(3))
            if 0.01 < t < L - 0.01:
                q = [a[i] + d[i] * t for i in range(3)]
                if math.dist(q, p_) < 2e-3:
                    ts.append(t)
        prev = a
        for t in sorted(set(round(t, 4) for t in ts)):
            q = tuple(a[i] + d[i] * t for i in range(3))
            out.append((prev, q))
            prev = q
        out.append((prev, b))
    return out


COUPLING_EVERY = 4.0                   # a pipe comes in 4 m lengths


def _fittings(legs, D):
    """The fittings of a run, as they are made: at every elbow/tee a hub
    (the fitting's body) with a socket a size up on each leg, and a
    straight coupling (ข้อต่อตรง) every 4 m along a long leg.
    → (sockets [(a, b, D)], hubs [(centre, r)])."""
    ends = {}
    for a, b in legs:
        for p_, q_ in ((a, b), (b, a)):
            key = (round(p_[0], 3), round(p_[1], 3), round(p_[2], 3))
            L = math.dist(p_, q_)
            if L < 1e-6:
                continue
            ends.setdefault(key, []).append((p_, tuple((q_[i] - p_[i]) / L for i in range(3))))
    socks, hubs = [], []
    ln = max(0.045, D / 1000.0 * 1.1)
    for key, items in ends.items():
        dirs = [d for _p, d in items]
        if len(dirs) < 2:
            continue
        if len(dirs) == 2 and sum(dirs[0][i] * dirs[1][i] for i in range(3)) < -0.999:
            continue                                   # straight on: no fitting
        p_ = items[0][0]
        hubs.append((p_, D / 1000.0 * 0.66))
        for d in dirs:
            socks.append((tuple(p_[i] + d[i] * D / 1000.0 * 0.35 for i in range(3)),
                          tuple(p_[i] + d[i] * ln for i in range(3)), D * 1.32))
    for a, b in legs:
        L = math.dist(a, b)
        n = int(L / COUPLING_EVERY - 1e-6)
        for k in range(1, n + 1):
            t = k * COUPLING_EVERY
            if L - t < 0.5:
                continue
            d = [(b[i] - a[i]) / L for i in range(3)]
            socks.append((tuple(a[i] + d[i] * (t - ln) for i in range(3)),
                          tuple(a[i] + d[i] * (t + ln) for i in range(3)), D * 1.28))
    return socks, hubs


def _ball(mesh, c, r, n=8):
    """A sphere of quads (a fitting's hub)."""
    from PySide6.QtGui import QVector3D
    rings = [(r * math.cos(math.pi * (i / n - 0.5)), r * math.sin(math.pi * (i / n - 0.5)))
             for i in range(n + 1)]
    m = 2 * n
    for i in range(n):
        (r0, z0), (r1, z1) = rings[i], rings[i + 1]
        for j in range(m):
            a0, a1 = 2 * math.pi * j / m, 2 * math.pi * (j + 1) / m
            p = [(c[0] + r0 * math.cos(a0), c[1] + r0 * math.sin(a0), c[2] + z0),
                 (c[0] + r0 * math.cos(a1), c[1] + r0 * math.sin(a1), c[2] + z0),
                 (c[0] + r1 * math.cos(a1), c[1] + r1 * math.sin(a1), c[2] + z1),
                 (c[0] + r1 * math.cos(a0), c[1] + r1 * math.sin(a0), c[2] + z1)]
            q = [v for k, v in enumerate(p) if math.dist(v, p[k - 1]) > 1e-9]
            if len(q) >= 3:
                mesh.add_face([QVector3D(*v) for v in q])


def _seg_closest(a, b, c, d):
    """Closest points of segments ab and cd → (s, t, p, q, dist)."""
    u = [b[i] - a[i] for i in range(3)]
    v = [d[i] - c[i] for i in range(3)]
    w = [a[i] - c[i] for i in range(3)]
    A = sum(x * x for x in u)
    B_ = sum(u[i] * v[i] for i in range(3))
    C = sum(x * x for x in v)
    D_ = sum(u[i] * w[i] for i in range(3))
    E_ = sum(v[i] * w[i] for i in range(3))
    den = A * C - B_ * B_
    s = 0.0 if den < 1e-12 else min(max((B_ * E_ - C * D_) / den, 0.0), 1.0)
    t = (B_ * s + E_) / C if C > 1e-12 else 0.0
    if t < 0.0:
        t = 0.0
        s = min(max(-D_ / A, 0.0), 1.0) if A > 1e-12 else 0.0
    elif t > 1.0:
        t = 1.0
        s = min(max((B_ - D_) / A, 0.0), 1.0) if A > 1e-12 else 0.0
    p = [a[i] + u[i] * s for i in range(3)]
    q = [c[i] + v[i] * t for i in range(3)]
    return s, t, p, q, math.dist(p, q)


def under_beams(E, level, gap) -> float:
    """How far under the floor of ``level`` a pipe in the ceiling void runs so it passes under every beam of that
    floor (the deepest beam + ``gap``) — never through a beam (owner 29 Dec «ไม่เจาะผ่าน»); at least the old 0.25 m."""
    lib = E.get("lib") or {}
    hs = [float((lib.get(b.get("mark")) or {}).get("h") or 0.0) for b in E.get("beams") or []
          if b.get("level") == level]
    return max(0.25, (max(hs) if hs else 0.0) + gap)


def structure_boxes(E) -> list:
    """(x0, y0, z0, x1, y1, z1) of every column, stump and footing of the model (E coordinates)."""
    lib = E.get("lib") or {}
    out = []
    for key, dims in (("columns", ("b", "h")), ("stumps", ("b", "h")), ("footings", ("w", "l"))):
        for e in E.get(key) or []:
            spec = lib.get(e.get("mark")) or {}
            a = float(spec.get(dims[0]) or 0.20)
            b = float(spec.get(dims[1]) or a)
            if e.get("nodes"):                            # a combined footing: skip (its own long box)
                continue
            out.append((float(e["x"]) - a / 2, float(e["y"]) - b / 2, float(e["z0"]),
                        float(e["x"]) + a / 2, float(e["y"]) + b / 2, float(e["z1"])))
    return out


def _leg_box_hit(a, b, box, r):
    """True when the leg a→b (a pipe of radius r) passes through ``box`` (not merely touching an end)."""
    lo, hi = 0.0, 1.0
    for i in range(3):
        d = b[i] - a[i]
        mn, mx = box[i] - r, box[i + 3] + r
        if abs(d) < 1e-9:
            if not (mn < a[i] < mx):
                return False
            continue
        t0, t1 = (mn - a[i]) / d, (mx - a[i]) / d
        if t0 > t1:
            t0, t1 = t1, t0
        lo, hi = max(lo, t0), min(hi, t1)
        if lo >= hi:
            return False
    return hi - lo > 1e-6


def round_structure(legs, D, boxes, clear=0.03, tries=40) -> list:
    """``legs`` with every straight run in plan along x or y that would pass through a column / stump / footing
    turned round it: two 90° elbows out to the side of the box, along it, two back (the height carried on as it
    was, so a drain keeps its fall). A vertical leg or a run that starts/ends inside a box is left (its fitting
    stands there)."""
    r = D / 2000.0
    legs = [tuple(map(tuple, l_)) for l_ in legs]
    for _ in range(tries):
        done = True
        for i, (a, b) in enumerate(legs):
            ax = 0 if abs(b[1] - a[1]) < 1e-6 and abs(b[0] - a[0]) > 1e-6 else \
                1 if abs(b[0] - a[0]) < 1e-6 and abs(b[1] - a[1]) > 1e-6 else None
            if ax is None:
                continue
            for bx in boxes:
                if not _leg_box_hit(a, b, bx, r):
                    continue
                inside = [all(bx[k] - r <= p[k] <= bx[k + 3] + r for k in range(3)) for p in (a, b)]
                if any(inside):
                    continue
                cx = 1 - ax
                sg = 1.0 if b[ax] > a[ax] else -1.0
                u_in = (bx[ax] if sg > 0 else bx[ax + 3]) - sg * (r + clear)
                u_out = (bx[ax + 3] if sg > 0 else bx[ax]) + sg * (r + clear)
                lo_side = a[cx] - (bx[cx] - r - clear)
                hi_side = (bx[cx + 3] + r + clear) - a[cx]
                v = bx[cx] - r - clear if lo_side <= hi_side else bx[cx + 3] + r + clear
                L = b[ax] - a[ax]

                def at(u, vv=None):
                    t = (u - a[ax]) / L
                    p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
                    if vv is not None:
                        p[cx] = vv
                    return tuple(p)
                pts = [a, at(u_in), at(u_in, v), at(u_out, v), at(u_out), b]
                legs[i:i + 1] = [(p, q) for p, q in zip(pts, pts[1:]) if math.dist(p, q) > 1e-4]
                done = False
                break
            if not done:
                break
        if done:
            break
    return legs


def avoid_clashes(legs, D, others, clear=0.02, tries=80):
    """Re-route the water-supply ``legs`` (Ø ``D`` mm) round every other
    pipe [(legs, Ø mm)…] they would touch: a C-shaped jog (two elbows out,
    two back) under/over a pipe it crosses, or to the side of one it runs
    beside or meets standing up — the supply is under pressure, so it may
    jog; the drains keep their fall. The jog tried first is the one whose
    own legs touch nothing. A clash within 4 cm of a joint is the joint's
    fitting and is left. → (legs, number of jogs)."""
    r1 = D / 2000.0
    obs = [(a, b, Do / 2000.0) for o_legs, Do in others for a, b in o_legs
           if math.dist(a, b) > 1e-6]
    legs = list(legs)
    jogs = 0
    skip = set()

    def clash(a, b, end_gap=0.04):
        L = math.dist(a, b)
        if L < 1e-6:
            return None
        for oi, (c, d, ro) in enumerate(obs):
            need = r1 + ro + clear
            if any(min(a[i], b[i]) - need > max(c[i], d[i]) or
                   max(a[i], b[i]) + need < min(c[i], d[i]) for i in range(3)):
                continue
            s_, t_, p, q, dist = _seg_closest(a, b, c, d)
            if dist >= need:
                continue
            if end_gap / L < s_ < 1.0 - end_gap / L:
                return oi, s_, p, q, need, dist
            # side by side, the closest point lands on an end: look along it
            n_ = max(2, int(L / 0.05))
            for m in range(1, n_):
                sm = m / n_
                if not (end_gap / L < sm < 1.0 - end_gap / L):
                    continue
                pm = [a[i] + (b[i] - a[i]) * sm for i in range(3)]
                _s2, _t2, _p2, qm, dm = _seg_closest(pm, pm, c, d)
                if dm < need:
                    return oi, sm, pm, qm, need, dm
        return None

    def free(pts):
        return all(clash(p_, q_, 0.0) is None for p_, q_ in zip(pts, pts[1:])
                   if math.dist(p_, q_) > 1e-6)

    for _ in range(tries):
        hit = None
        for k, (a, b) in enumerate(legs):
            if math.dist(a, b) < 0.05:
                continue
            h = clash(a, b)
            if h and (k, h[0]) not in skip and (a, b, h[0]) not in skip:
                hit = (k, h)
                break
        if hit is None:
            break
        k, (oi, s_, p, q, need, dist) = hit
        a, b = legs[k]
        c, d, ro = obs[oi]
        L = math.dist(a, b)
        du = [(b[i] - a[i]) / L for i in range(3)]
        Lo = math.dist(c, d)
        ev = [(d[i] - c[i]) / Lo for i in range(3)]
        cos = abs(sum(du[i] * ev[i] for i in range(3)))
        w = ro + r1 + clear + 0.06
        if cos > 0.9:
            # side by side: jog over the whole stretch they share
            ts = sorted(sum((x[i] - a[i]) * du[i] for i in range(3)) for x in (c, d))
            t0, t1 = ts[0] - w, ts[1] + w
        else:
            t0, t1 = s_ * L - w, s_ * L + w
        t0, t1 = max(t0, 0.03), min(t1, L - 0.03)
        if t1 - t0 < 2 * (r1 + ro):
            skip.add((a, b, oi))
            continue
        # the ways out: under or to either side (never up into the beams)
        side = [-du[1], du[0], 0.0]
        ns = math.hypot(side[0], side[1])
        if ns < 1e-6:                                  # a riser: sideways ⟂ the obstacle
            side = [-ev[1], ev[0], 0.0]
            ns = math.hypot(side[0], side[1]) or 1.0
        side = [x / ns for x in side]
        off = [p[i] - q[i] for i in range(3)]
        cands = []
        dz = off[2]
        cands.append(([0.0, 0.0, -1.0], (need + dz) + 0.01 if dz > -need else 0.0))
        for sg in (1.0, -1.0):
            j = [x * sg for x in side]
            sep = sum(off[i] * j[i] for i in range(3))
            cands.append((j, need - sep + 0.02))
        done = False
        for j, amount in sorted(cands, key=lambda c_: c_[1]):
            if amount <= 0.0 or (abs(j[2]) > 0.5 and abs(du[2]) > 0.9):
                continue
            amount = max(amount, 0.05)
            p1 = tuple(a[i] + du[i] * t0 for i in range(3))
            p4 = tuple(a[i] + du[i] * t1 for i in range(3))
            p2 = tuple(p1[i] + j[i] * amount for i in range(3))
            p3 = tuple(p4[i] + j[i] * amount for i in range(3))
            if not free([p1, p2, p3, p4]):
                continue
            legs[k:k + 1] = [(a, p1), (p1, p2), (p2, p3), (p3, p4), (p4, b)]
            jogs += 1
            done = True
            break
        if not done:
            skip.add((a, b, oi))
    return legs, jogs


TANK_R = 0.55                          # the round tank's radius
TANK_IN = 0.75                         # inlet depth under the ground
TANK_OUT = 0.80                        # outlet: 5 cm lower
TANK_RING = 1.60                       # tank centre beyond the drain ring
MH_OFF = TANK_R + 0.55                 # MH-01 centre, tank side of the ring


#: a septic tank / grease trap at least this far from the pool (owner, 16 Dec «ให้ห่างจากสระไม่น้อยกว่า 3 เมตร
#: … ทุกอาคารที่มีสระ»: the tank had landed inside the pool)
POOL_CLEAR = 3.0


def pool_keepout(data):
    """(x0, y0, x1, y1) of the pool's shell with its coping and the equipment pit — None without a pool."""
    try:
        from core import wanic_pool as PO
        lay = PO.layout(data)
    except Exception:                                # noqa: BLE001
        return None
    if not lay:
        return None
    c = PO.COPING
    x0, y0 = lay["x0"] - c, lay["y0"] - c
    x1, y1 = lay["x0"] + lay["W"] + c, lay["y0"] + lay["D"] + c
    px, py = lay["pit"]
    x0, x1 = min(x0, px), max(x1, px + PO.PIT[0])
    y0, y1 = min(y0, py), max(y1, py + PO.PIT[1])
    return (x0, y0, x1, y1)


def clear_of_pool(pt, r, keep) -> bool:
    """A round thing of radius ``r`` at ``pt`` lies ≥ POOL_CLEAR from the pool's edge."""
    if keep is None:
        return True
    x0, y0, x1, y1 = keep
    dx = max(x0 - pt[0], 0.0, pt[0] - x1)
    dy = max(y0 - pt[1], 0.0, pt[1] - y1)
    return math.hypot(dx, dy) - r >= POOL_CLEAR - 1e-6


def tank_spot(sp, box, far, keep, r=TANK_R):
    """The tank beyond the drain ring, nearest the bathroom's soil point ``sp`` — on the side of the house
    closest to it, slid along that side (or another side) until it is POOL_CLEAR from the pool."""
    sx, sy = sp
    X0, Y0, X1, Y1 = box
    cands = []
    for k in range(0, 41):
        for sg in ((1,) if k == 0 else (1, -1)):
            o = sg * 0.5 * k
            ys_, xs_ = min(max(sy + o, Y0), Y1), min(max(sx + o, X0), X1)
            cands += [(abs(sx - X0) + abs(o), (X0 - far, ys_)), (abs(X1 - sx) + abs(o), (X1 + far, ys_)),
                      (abs(sy - Y0) + abs(o), (xs_, Y0 - far)), (abs(Y1 - sy) + abs(o), (xs_, Y1 + far))]
    ok = [c for c in cands if clear_of_pool(c[1], r, keep)]
    return min(ok or cands, key=lambda c: c[0])[1]


def tank_axes(tank, box):
    """(toward the building, along the building) unit vectors at the tank."""
    tx, ty = tank
    X0, Y0, X1, Y1 = box
    cands = [(abs(tx - X0), (1, 0)), (abs(tx - X1), (-1, 0)), (abs(ty - Y0), (0, 1)),
             (abs(ty - Y1), (0, -1))]
    to_b = min(cands)[1]
    if X0 - 1e-6 <= tx <= X1 + 1e-6:
        to_b = (0, 1) if ty < Y0 else (0, -1)
    elif Y0 - 1e-6 <= ty <= Y1 + 1e-6:
        to_b = (1, 0) if tx < X0 else (-1, 0)
    return to_b, (-to_b[1], to_b[0])


def treated_route(tank, box, gl, holes=(), ring_d=None):
    """The treated water out of the tank into the nearest manhole of the
    drain ring: the outlet socket on the tank's side (90° from the inlet,
    on the manhole's side), along to the manhole's line, one elbow and
    straight into its wall — falling 1:100."""
    tx, ty = tank
    ring_d = TANK_RING if ring_d is None else ring_d
    to_b, u = tank_axes(tank, box)
    r = TANK_R
    near = [h for h in holes
            if abs((h[0] - tx) * to_b[0] + (h[1] - ty) * to_b[1] - ring_d) < 0.05]
    sg, s_m = 1.0, r + 0.45
    end_d = ring_d
    if near:
        h = min(near, key=lambda h: abs((h[0] - tx) * u[0] + (h[1] - ty) * u[1]))
        s_h = (h[0] - tx) * u[0] + (h[1] - ty) * u[1]
        if abs(s_h) < 2.5:
            sg = 1.0 if s_h >= 0 else -1.0
            s_m = max(abs(s_h), r + 0.35)
            if abs(abs(s_h) - s_m) < 1e-6:
                end_d = ring_d - 0.40              # the manhole's outer face
    o0 = (tx + u[0] * r * sg, ty + u[1] * r * sg)
    turn = (tx + u[0] * s_m * sg, ty + u[1] * s_m * sg)
    ring = (turn[0] + to_b[0] * end_d, turn[1] + to_b[1] * end_d)
    legs, _z = _sloped([o0, turn, ring], gl - TANK_OUT)
    return legs


def ring_holes(E, s):
    """The drain ring's manholes (x, y): every corner and at most every 6 m."""
    half = float(E["lib"]["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    face = [(float(r["x"]) - half, float(r["y"]) - half, float(r["x"]) + float(r["w"]) + half,
             float(r["y"]) + float(r["d"]) + half) for r in rooms]
    d = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    ring = _outline(_close_notches([(a - d, b - d, c + d, e_ + d) for a, b, c, e_ in face]))
    holes = []
    for a, b in ring or ():
        L = math.dist(a, b)
        n = max(1, math.ceil(L / PIT_SP - 1e-9))     # บ่อพักทุก ~10 ม. (owner 20 Dec) + every corner
        for k in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            if not any(math.dist(p, q) < 1e-6 for q in holes):
                holes.append(p)
    return holes


def septic_members(B, tank, box, half_c, d_off, gl, holes=(), size_txt="Ø 1.10 × 1.60 ม. (1,200 ลิตร / 12 คน)"):
    """The septic tank as it is made: a round tank with a domed top, its
    access neck and lid at the ground, the inlet and outlet sockets
    (outlet 5 cm lower), the vent Ø 2", an inspection chamber on the soil
    line before it and the treated-water pipe out to the drain ring."""
    tx, ty = tank
    to_b, u = tank_axes(tank, box)
    bx = B._Boxes((tx, ty), u, 0.0)
    # local: s along u, d toward the building
    body = {"color": (0.30, 0.52, 0.42)}
    lid = {"color": (0.22, 0.38, 0.30)}
    pvc = {"color": (0.45, 0.45, 0.44)}
    r = 0.55
    z0, z1 = gl - 1.60, gl - 0.45
    bx.frustum(0.0, 0.0, r * 0.92, r * 0.92, r, r, z0, z0 + 0.10, body)
    bx.frustum(0.0, 0.0, r, r, r, r, z0 + 0.10, z1, body)
    for i in range(4):                                   # the dome
        a0, a1 = i / 4 * math.pi / 2, (i + 1) / 4 * math.pi / 2
        bx.frustum(0.0, 0.0, r * math.cos(a0), r * math.cos(a0), r * math.cos(a1) + 0.22 * (i == 3),
                   r * math.cos(a1) + 0.22 * (i == 3), z1 + 0.30 * math.sin(a0), z1 + 0.30 * math.sin(a1),
                   body)
    bx.frustum(0.0, 0.0, 0.25, 0.25, 0.25, 0.25, z1 + 0.30, gl + 0.05, body)   # neck
    bx.frustum(0.0, 0.0, 0.29, 0.29, 0.29, 0.29, gl + 0.05, gl + 0.09, lid)    # lid
    # the inlet/outlet sockets are drawn on the pipes (a hub at the wall)
    # the vent: a 2" stand-pipe off the dome, its rain cap a tee with
    # two down-turned elbows and a mesh — not a downspout
    bx.frustum(-0.30, -0.20, 0.03, 0.03, 0.03, 0.03, z1 + 0.10, gl + 1.80, pvc)
    bx.frustum(-0.30, -0.20, 0.04, 0.04, 0.04, 0.04, gl + 1.76, gl + 1.84, pvc)
    bx.box(-0.43, -0.17, -0.23, -0.17, gl + 1.77, gl + 1.83, pvc)
    for s_ in (-0.42, -0.18):
        bx.frustum(s_, -0.20, 0.03, 0.03, 0.03, 0.03, gl + 1.68, gl + 1.80, pvc)
    out = []
    g = bx.group("ถังบำบัดน้ำเสียสำเร็จรูป (ถังกลม ไร้อากาศ)", "structure", "septic",
                 "ถังบำบัด ST-01", "IfcTank")
    if g is not None:
        g.ext[B.EXT_KEY]["info"] = [
            ["ชนิด", "ถังบำบัดน้ำเสียสำเร็จรูป ทรงกลม ไร้อากาศ ชนิดมีตัวกลาง (มอก. 2550-2554)"],
            ["ขนาด", f"{size_txt}"],
            ["ท่อเข้า/ออก", "ท่อเข้า Ø 4\" ลึก 0.75 ม. · ท่อออก Ø 4\" ต่ำกว่า 0.05 ม."],
            ["ท่ออากาศ", "PVC Ø 2\" สูงจากดิน 1.80 ม. ปลายเป็นสามทางคว่ำ (หมวกกันฝน) บุตะแกรง"],
            ["ฝา", "Ø 0.50 ม. สูงกว่าดิน 0.05 ม."], ["จำนวน", "1 ชุด"],
            ["รายการ BOQ", "หมวด 11"]]
        out.append((g, "septic"))
    # inspection chamber on the soil line, between the drain ring and the tank
    mx, my = tx + to_b[0] * MH_OFF, ty + to_b[1] * MH_OFF
    c = 0.20
    g = _box(B, "บ่อตรวจ (บ่อพักท่อโสโครก) MH-01", "manhole",
             [(mx - c - 0.07, my - c - 0.07, gl - 1.00, mx + c + 0.07, my - c, gl + 0.05, "concrete"),
              (mx - c - 0.07, my + c, gl - 1.00, mx + c + 0.07, my + c + 0.07, gl + 0.05, "concrete"),
              (mx - c - 0.07, my - c, gl - 1.00, mx - c, my + c, gl + 0.05, "concrete"),
              (mx + c, my - c, gl - 1.00, mx + c + 0.07, my + c, gl + 0.05, "concrete"),
              (mx - c, my - c, gl - 1.00, mx + c, my + c, gl - 0.92, "concrete"),
              (mx - c, my - c, gl + 0.01, mx + c, my + c, gl + 0.05, "drain")],
             [("ชนิด", "บ่อตรวจท่อโสโครก ค.ส.ล. 0.40×0.40 ม. ฝาปิดสนิท"),
              ("ตำแหน่ง", "ก่อนเข้าถังบำบัด 0.55 ม. ด้านนอกแนวท่อระบายน้ำ"), ("จำนวน", "1 บ่อ"), ("รายการ BOQ", "หมวด 11")],
             "IfcDistributionChamberElement")
    if g is not None:
        out.append((g, "manhole"))
    # treated water out to the drain ring
    legs = treated_route(tank, box, gl, holes)
    g = _pipes_group(B, legs, 100.0, COL["soil"], "ท่อน้ำที่ผ่านการบำบัด PVC Ø 4\" → ท่อระบายน้ำ",
                     "pipe_drain", [("ชนิด", "ท่อ PVC Ø 4\" ลาด 1:100 จากท่อออกถังบำบัดลงท่อระบายน้ำรอบอาคาร"),
                                    ("รายการ BOQ", "หมวด 11")], fittings=True,
                     sockets_at=[legs[0][0]] if legs else ())
    if g is not None:
        out.append((g, "pipe_drain"))
    # บ่อพักตะแกรง SP (the SN sheets' screen pit, «แบบขยายบ่อดักไขมัน บ่อพักตะแกรง»): on the treated-water line
    # before it joins the drain ring — the BOQ's SP, now drawn (owner 25 Dec «ทำที่ยังไม่ได้ทำ»)
    if legs:
        from core import wanic_sanitary as SAN
        sp = SAN.SCREEN_PIT
        flat = [lg for lg in legs if math.hypot(lg[1][0] - lg[0][0], lg[1][1] - lg[0][1]) > 0.05]
        hw, hl, w_ = sp["w"] / 2, sp["l"] / 2, sp["wall"]
        outer = hw + w_ + 0.05                      # its outer half and a little room
        keep = [((h_[0], h_[1]), 0.40 + outer) for h_ in holes or ()]          # the ring's manholes 0.60 + walls
        keep += [((tx, ty), TANK_R + 0.30 + outer), ((mx, my), c + 0.07 + outer)]   # the tank (neck/vent), MH-01
        if flat:                                    # where it joins the ring (the Ø 0.30 pipe or a manhole)
            keep.append(((flat[-1][1][0], flat[-1][1][1]), outer + 0.20))

        def clear(q):
            return all(max(abs(q[0] - k_[0]), abs(q[1] - k_[1])) >= r_ if r_ < TANK_R + 0.30
                       else math.dist(q, k_) >= r_ for k_, r_ in keep)
        spot = None
        for a_, b_ in reversed(flat):               # nearest the drain first, back toward the tank
            L_ = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
            n_ = max(int(L_ / 0.05), 1)
            for i_ in range(n_ + 1):
                f_ = 1.0 - i_ / n_
                q = (a_[0] + (b_[0] - a_[0]) * f_, a_[1] + (b_[1] - a_[1]) * f_)
                if clear(q):
                    spot = q
                    break
            if spot:
                break
        if spot is None and flat:                   # nowhere clear: the middle of the longest run (still drawn = billed)
            a_, b_ = max(flat, key=lambda lg: math.dist(lg[0][:2], lg[1][:2]))
            spot = ((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
        if spot:
            px, py = spot
            zb = gl - sp["depth"] - 0.10
            g = _box(B, f"บ่อพักตะแกรง SP ค.ส.ล. ภายใน {sp['w']:.2f}×{sp['l']:.2f} ลึก {sp['depth']:.2f} ม.", "manhole",
                     [(px - hw - w_, py - hl - w_, zb, px + hw + w_, py - hl, gl + 0.05, "concrete"),
                      (px - hw - w_, py + hl, zb, px + hw + w_, py + hl + w_, gl + 0.05, "concrete"),
                      (px - hw - w_, py - hl, zb, px - hw, py + hl, gl + 0.05, "concrete"),
                      (px + hw, py - hl, zb, px + hw + w_, py + hl, gl + 0.05, "concrete"),
                      (px - hw, py - hl, zb, px + hw, py + hl, zb + 0.10, "concrete"),
                      (px - hw, py - hl, gl + 0.01, px + hw, py + hl, gl + 0.05, "drain")],
                     [("ชนิด", f"บ่อพักตะแกรง ค.ส.ล. ภายใน {sp['w']:.2f}×{sp['l']:.2f} ม. ลึก {sp['depth']:.2f} ม. "
                               f"{sp['screen']} ฝาปิด"),
                      ("ตำแหน่ง", "บนท่อน้ำที่ผ่านการบำบัด ก่อนลงท่อระบายน้ำรอบอาคาร"), ("จำนวน", "1 บ่อ"),
                      ("รายการ BOQ", "หมวด 11")], "IfcDistributionChamberElement")
            if g is not None:
                out.append((g, "manhole"))
    return out


TANK_VENT_L = 2.15       # the septic tank's 2" vent: off the dome (GL − 0.35) to its rain cap (GL + 1.80)
VENT_OFF = 0.12          # the vent stands this far along the wall from the soil main (clear of the stack)
VENT_OUT = 0.15          # its end this far outside the wall's face, turned down under the eaves


def drain_routes(E, fx_pts, tank, box, half_c, d_off, vents=None):
    """Soil and grey-water legs [((x, y, z), (x, y, z))…], every run
    falling 1:100.

    Each bathroom has two mains square to its nearest outside wall, 0.40 m
    apart: soil (WC, urinal, Ø 4") 0.75 m deep to the septic tank — under
    the drain ring — and grey water (basin, shower, floor drain, Ø 2")
    0.35 m deep to the drain ring. A fitting's branch runs along the wall
    into its main; upstairs the branches run in the ceiling void to a stack
    inside the outside wall that drops into the main. The two depths keep
    the systems apart, and a grey branch steps round any soil drop it
    would meet — nothing rides over anything else.

    ``vents`` (a list) gets the vent of every bathroom with a WC (owner 25 Dec, the BOQ's vent drawn): a
    Ø 1½" pipe off the soil main inside the outside wall, up the wall to just under the ring beam, out
    through the wall and turned down under the eaves (a down-turned elbow with a mesh)."""
    from core import wanic_building as B
    H = E["H"]
    X0, Y0, X1, Y1 = box
    soil, grey = [], []
    base = E["floors"][0]["rooms"]
    gl = float(E.get("GL", 0.0))
    z_grey = -(float(E["settings"].get("gb_h", 0.4) or 0.4) + 0.12)   # under the beams
    SIDES = (((-1, 0), lambda: -(X0 - half_c)), ((1, 0), lambda: X1 + half_c),
             ((0, -1), lambda: -(Y0 - half_c)), ((0, 1), lambda: Y1 + half_c))

    def ac(nrm, x, y):                     # plan → (along the wall, out)
        return (y, x * nrm[0]) if nrm[0] else (x, y * nrm[1])

    def xy(nrm, a, c):
        return (c * nrm[0], a) if nrm[0] else (a, c * nrm[1])

    clusters = {}
    for e, (x, y), _n in fx_pts:
        t = e["fx"].get("type")
        if t not in SOIL_TYPES + GREY_TYPES:
            continue
        rm = B.room_at(base, x, y)
        key = rm.get("id") if rm else (round(x), round(y))
        clusters.setdefault(key, []).append((e, x, y, t in SOIL_TYPES))
    for items in clusters.values():
        cx = sum(i[1] for i in items) / len(items)
        cy = sum(i[2] for i in items) / len(items)
        nrm, face_c = min(((n_, f()) for n_, f in SIDES),
                          key=lambda nf: nf[1] - ac(nf[0], cx, cy)[1])
        a_c = ac(nrm, cx, cy)[0]
        s_items = [i for i in items if i[3]]
        g_items = [i for i in items if not i[3]]
        a_s = sum(ac(nrm, i[1], i[2])[0] for i in s_items) / len(s_items) if s_items else a_c
        if g_items:
            ga = sum(ac(nrm, i[1], i[2])[0] for i in g_items) / len(g_items)
            a_g = a_s + (0.40 if ga >= a_s else -0.40)
        else:
            a_g = a_s + 0.40
        c_in = face_c - half_c - 0.20              # the stacks, inside, clear of the beam
        drops = []                                 # soil verticals (x, y)
        for system, its, a_m, deep, legs in (
                ("soil", s_items, a_s, gl - 0.75, soil), ("grey", g_items, a_g, z_grey, grey)):
            if not its:
                continue
            ground = [i for i in its if i[0]["floor"] == 0]
            upper = [i for i in its if i[0]["floor"] > 0]
            cs = [ac(nrm, i[1], i[2])[1] for i in ground] + ([c_in] if upper else [])
            c0 = min(cs)
            # the main: from the deepest fitting out through the wall
            if system == "soil" and tank is not None:
                ta, tc = ac(nrm, *tank)
                c_mh = tc - MH_OFF                   # through the inspection chamber
                pts = [(a_m, c0), (a_m, c_mh), (ta, c_mh), (ta, tc - TANK_R)]
                pts = [p_ for i, p_ in enumerate(pts) if i == 0 or math.dist(p_, pts[i - 1]) > 1e-3]
                run_len = sum(math.dist(p_, q_) for p_, q_ in zip(pts, pts[1:]))
                # start just high enough to fall 1:100 into the inlet socket
                deep = gl - TANK_IN + run_len * SLOPE
                run, _z = _sloped([xy(nrm, a_, c_) for a_, c_ in pts], deep)
                legs += run
            else:
                # under the floor to just outside the wall, down into the
                # ground, then on to the drain ring
                pts = [(a_m, c0), (a_m, face_c + 0.30)]
                run, zf = _sloped([xy(nrm, a_, c_) for a_, c_ in pts], deep)
                legs += run
                zo = min(zf, gl - 0.30)
                p_ = xy(nrm, a_m, face_c + 0.30)
                if zf - zo > 1e-3:
                    legs.append(((p_[0], p_[1], zf), (p_[0], p_[1], zo)))
                run, _z = _sloped([p_, xy(nrm, a_m, face_c + d_off)], zo)
                legs += run

            def zm(c, c0=c0, deep=deep):           # the main's height at c
                return deep - (c - c0) * SLOPE
            for e, x, y, _s in ground:
                fa, fc = ac(nrm, x, y)
                zj = zm(fc)
                path = [(fa, fc), (a_m, fc)]
                if system == "grey":
                    # step round a soil drop on the way
                    for dx_, dy_ in drops:
                        da, dc = ac(nrm, dx_, dy_)
                        if abs(dc - fc) < 0.15 and min(fa, a_m) - 0.1 <= da <= max(fa, a_m) + 0.1:
                            jog = fc + (0.20 if dc <= fc else -0.20)
                            path = [(fa, fc), (fa, jog), (a_m, jog)]
                            zj = zm(jog)
                            break
                length = sum(math.dist(p_, q_) for p_, q_ in zip(path, path[1:]))
                z_top = zj + length * SLOPE
                legs.append(((x, y, e["floor"] * H), (x, y, z_top)))
                if system == "soil":
                    drops.append((x, y))
                r_, _z = _sloped([xy(nrm, a_, c_) for a_, c_ in path], z_top)
                legs += r_
            if upper:
                foot_ = xy(nrm, a_m, c_in)               # where the stack meets the main under the floor
                top_k = max(i[0]["floor"] for i in upper)
                st = wall_spot(E, foot_[0], foot_[1], range(top_k)) or foot_   # against a wall all the way down
                zc_low = None
                for e, x, y, _s in upper:
                    zc = e["floor"] * H - under_beams(E, e["floor"], 0.20)
                    legs.append(((x, y, e["floor"] * H), (x, y, zc)))
                    if st is foot_:
                        fa, fc = ac(nrm, x, y)
                        pts_ = [xy(nrm, a_, c_) for a_, c_ in ((fa, fc), (a_m, fc), (a_m, c_in))]
                    else:                              # in the ceiling void, square, to the stack
                        pts_ = [(x, y), (st[0], y), st]
                    pts_ = [p_ for i_, p_ in enumerate(pts_) if i_ == 0 or math.dist(p_, pts_[i_ - 1]) > 1e-3]
                    r_, zend = _sloped(pts_, zc)
                    legs += r_
                    zc_low = zend if zc_low is None else max(zc_low, zend)   # the stack from the highest branch down
                if st is foot_:
                    legs.append(((st[0], st[1], zc_low), (st[0], st[1], zm(c_in))))
                else:                                  # down the wall, then under the floor into the main
                    run_ = [st, (foot_[0], st[1]), foot_]
                    run_ = [p_ for i_, p_ in enumerate(run_) if i_ == 0 or math.dist(p_, run_[i_ - 1]) > 1e-3]
                    ln_ = sum(math.dist(p_, q_) for p_, q_ in zip(run_, run_[1:]))
                    zb_ = zm(c_in) + ln_ * SLOPE
                    legs.append(((st[0], st[1], zc_low), (st[0], st[1], zb_)))
                    if len(run_) > 1:
                        r_, _z = _sloped(run_, zb_)
                        legs += r_
                if system == "soil":
                    drops.append(st)
            if system == "soil" and vents is not None:
                c_v = max(c_in, c0)
                # along the wall clear of every window and door on it (any storey) and of the columns and
                # the walls that meet it — the riser stands in the room against the wall (owner 25 Dec)
                line_c = face_c - half_c
                blocks = []
                for wl in E["walls"]:
                    (pa, pc), (qa, qc) = ac(nrm, *wl["p0"]), ac(nrm, *wl["p1"])
                    if abs(pc - line_c) < 0.05 and abs(qc - line_c) < 0.05:          # on this side's line
                        blocks += [(pa, half_c + 0.12), (qa, half_c + 0.12)]
                        for op in wl["openings"]:
                            ow = B.opening_size(op, E["settings"])[0]
                            blocks.append((ac(nrm, float(op["x"]), float(op["y"]))[0], ow / 2 + 0.10))
                    elif min(pc, qc) - 0.05 <= c_v <= max(pc, qc) + 0.05 and abs(pa - qa) < 0.05:
                        blocks.append((pa, 0.12))                                    # a wall meeting it
                away = -1.0 if a_g > a_m else 1.0                                    # away from the grey main
                a_v = a_m + away * VENT_OFF
                for k_ in range(1, 41):
                    cand = [a_m + sg_ * k_ * VENT_OFF for sg_ in (away, -away)]
                    cand = [c_ for c_ in cand if abs(c_ - a_g) > 0.15]
                    ok_ = [c_ for c_ in cand if all(abs(c_ - ab) >= r_ for ab, r_ in blocks)]
                    if ok_:
                        a_v = ok_[0]
                        break
                z_m = zm(c_v)
                rb = float(((E.get("lib") or {}).get("RB1") or {}).get("h", 0.40) or 0.40)
                z_out = E["n"] * H - rb - 0.10                                # under the ring beam
                p0, p1, p2 = xy(nrm, a_m, c_v), xy(nrm, a_v, c_v), xy(nrm, a_v, face_c - half_c + VENT_OUT)
                vents += [((p0[0], p0[1], z_m), (p1[0], p1[1], z_m)),
                          ((p1[0], p1[1], z_m), (p1[0], p1[1], z_out)),
                          ((p1[0], p1[1], z_out), (p2[0], p2[1], z_out)),
                          ((p2[0], p2[1], z_out), (p2[0], p2[1], z_out - 0.10))]
    return soil, grey


def _pipes_group(B, legs, D, color, name, kind, info, fittings=False, sockets_at=()):
    """Pipe legs (round, ``D`` mm) as one group, with a socket (elbow/tee)
    at every joint that turns when ``fittings``."""
    from core import wanic_profiles as P
    from core.group import Group
    from core.mesh import Mesh
    mesh = Mesh()
    if legs and not any(r and r[0] == "ความยาว" for r in info or []):   # every pipe states its length (BOQ)
        info = list(info or []) + [("ความยาว", f"{sum(math.dist(a_, b_) for a_, b_ in legs):.2f} ม.")]
    legs = _split_at_joints(legs)
    parts = [(a, b, D) for a, b in legs]
    hubs = []
    if fittings:
        socks, hubs = _fittings(legs, D)
        parts += socks
    # a socket where a run enters a tank/chamber wall
    for p_ in sockets_at:
        for a, b in legs:
            for e_, o_ in ((a, b), (b, a)):
                if math.dist(e_, p_) < 0.02:
                    L = math.dist(e_, o_)
                    t_ = min(0.10, L)
                    q_ = tuple(e_[i] + (o_[i] - e_[i]) / L * t_ for i in range(3))
                    parts.append((e_, q_, D * 1.32))
    for a, b, d_ in parts:
        if math.dist(a, b) < 0.01:
            continue
        g = P.build_member({"family": "round", "params": {"D": d_}, "path": [a, b],
                            "anchor": "c", "ifc": "IfcPipeSegment", "name": name})
        if isinstance(g, str) or g is None:
            continue
        for f in g.mesh.faces:
            mesh.add_face([v.position for v in f.loop])
    for c, r in hubs:
        _ball(mesh, c, r)
    if not mesh.faces:
        return None
    g = Group(mesh, name=name)
    g.ifc = {"class": "IfcPipeSegment", "name": name}
    g.material = {"color": color}
    total = sum(math.dist(a, b) for a, b in legs)
    info = list(info) + [("ความยาวรวม", f"{total:.2f} ม.")]
    B._tag(g, "structure", kind, name, info)
    return g


#: a surface-mounted device box (บ็อกลอย) stands this far off the wall face — wiring in surface
#: conduit (owner, 2 Dec: «เดินร้อยท่อ … ไม่เจาะผนัง»), nothing is cut into the wall
DEVICE_DEPTH = 0.040


def device_parts(dv) -> list:
    """อุปกรณ์ไฟฟ้าเสมือนจริง (owner 18 Dec image 450 «อุปกรณ์ไฟฟ้า ให้เสมือนจริง»): a device as it is fitted — the
    surface box (บ็อกลอย), its cover plate a little larger on its face, and on the plate a switch's rocker or
    an outlet's two earthed sockets: boxes (x0, y0, z0, x1, y1, z1, colour)."""
    x0, y0, z0, x1, y1, z1, c = dv["box"]
    nx, ny = dv["n"]
    out = [(x0, y0, z0, x1, y1, z1, c)]
    px, py = dv["p"]
    zc = (z0 + z1) / 2
    along_x = abs(ny) > 0.5                          # the plate's width runs along x (a wall along x)
    half_w = (abs(x1 - x0) if along_x else abs(y1 - y0)) / 2
    half_h = (z1 - z0) / 2
    cu = (x0 + x1) / 2 if along_x else (y0 + y1) / 2
    face = DEVICE_DEPTH

    def slab(u0, u1, za, zb, d0, d1, col):
        if along_x:
            return (u0, py + ny * d0, za, u1, py + ny * d1, zb, col)
        return (px + nx * d0, u0, za, px + nx * d1, u1, zb, col)
    out.append(slab(cu - half_w - 0.008, cu + half_w + 0.008, zc - half_h - 0.008, zc + half_h + 0.008,
                    face - 0.002, face + 0.004, "plate"))
    if dv.get("kind") == "switch":
        out.append(slab(cu - 0.012, cu + 0.012, zc - 0.022, zc + 0.022, face + 0.004, face + 0.009, "rocker"))
    else:
        for du in (-0.028, 0.028):
            out.append(slab(cu + du - 0.015, cu + du + 0.015, zc - 0.015, zc + 0.015, face + 0.004, face + 0.005,
                            "socket"))
    return out


def room_devices(E, rec) -> list:
    """A room's switches (beside each door, latch side, 15 cm off the frame) and outlets (spread over
    the walls, clear of the openings): [{"kind", "p" (x, y on the wall face), "n" (into the room),
    "z" (the box's middle), "box" (x0, y0, z0, x1, y1, z1, colour)}]."""
    from core import wanic_building as B
    H = E["H"]
    drop = max(float(E["settings"].get("wet_drop") or 0.0), 0.0)
    rm, k = rec["room"], rec["floor"]
    x0, y0, x1, y1 = B.room_inner(E, rm, k)
    z = k * H - (drop if rec["kind"] == "wet" else 0.0)
    t = DEVICE_DEPTH
    out = []

    doors = [op for op in E["openings"] if op["floor"] == k and op["type"] != "window"
             and B._on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06)]
    ops_here = [op for op in E["openings"] if op["floor"] == k and
                B._on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06)]
    for op in doors[:max(rec["switches"], 1)]:
        ox, oy = float(op["op"]["x"]), float(op["op"]["y"])
        w = op["w"]
        if abs(oy - float(rm["y"])) < 0.07 or abs(oy - float(rm["y"]) - float(rm["d"])) < 0.07:
            sx = min(max(ox + w / 2 + 0.15, x0 + 0.1), x1 - 0.1)
            sy = y0 if abs(oy - float(rm["y"])) < 0.07 else y1
            ny = 1 if sy == y0 else -1
            out.append({"kind": "switch", "p": (sx, sy), "n": (0, ny), "z": z + H_SWITCH,
                        "box": (sx - 0.035, sy, z + H_SWITCH - 0.06, sx + 0.035,
                                sy + ny * t, z + H_SWITCH + 0.06, "device")})
        else:
            sy = min(max(oy + w / 2 + 0.15, y0 + 0.1), y1 - 0.1)
            sx = x0 if abs(ox - float(rm["x"])) < 0.07 else x1
            nx = 1 if sx == x0 else -1
            out.append({"kind": "switch", "p": (sx, sy), "n": (nx, 0), "z": z + H_SWITCH,
                        "box": (sx, sy - 0.035, z + H_SWITCH - 0.06, sx + nx * t,
                                sy + 0.035, z + H_SWITCH + 0.06, "device")})
    hz = H_OUTLET_WET if rec["kind"] in ("wet", "kitchen") else H_OUTLET
    cand = []
    for (sx, sy), (ux, uy), L, (nx, ny) in _edges(x0, y0, x1, y1):
        for f in (0.25, 0.75, 0.5):
            px, py = sx + ux * L * f, sy + uy * L * f
            if any(math.hypot(px - float(op["op"]["x"]), py - float(op["op"]["y"]))
                   < op["w"] / 2 + 0.25 for op in ops_here):
                continue
            cand.append((px, py, nx, ny))
    for px, py, nx, ny in cand[:rec["outlets"]]:
        out.append({"kind": "outlet", "p": (px, py), "n": (nx, ny), "z": z + hz,
                    "box": (px - 0.06 * abs(ny), py - 0.06 * abs(nx), z + hz - 0.04,
                            px + 0.06 * abs(ny) + nx * t, py + 0.06 * abs(nx) + ny * t,
                            z + hz + 0.04, "device")})
    pl = [el for el in rec.get("placed") or [] if el["type"] in ("switch", "outlet")]
    if pl:
        # placed on the drawing: each on the room's wall face nearest the point — a kind placed replaces
        # the automatic ones of that kind
        kinds = {el["type"] for el in pl}
        out = [dv for dv in out if dv["kind"] not in kinds]
        hz_ = H_OUTLET_WET if rec["kind"] in ("wet", "kitchen") else H_OUTLET
        for el in pl:
            px, py = float(el["x"]), float(el["y"])
            dists = ((abs(py - y0), "y0"), (abs(py - y1), "y1"), (abs(px - x0), "x0"), (abs(px - x1), "x1"))
            side = min(dists)[1]
            if side in ("y0", "y1"):
                sy = y0 if side == "y0" else y1
                ny = 1 if side == "y0" else -1
                px = min(max(px, x0 + 0.08), x1 - 0.08)
                p, n = (px, sy), (0, ny)
            else:
                sx = x0 if side == "x0" else x1
                nx = 1 if side == "x0" else -1
                py = min(max(py, y0 + 0.08), y1 - 0.08)
                p, n = (sx, py), (nx, 0)
            zc = z + (H_SWITCH if el["type"] == "switch" else hz_)
            hh, hw = (0.06, 0.035) if el["type"] == "switch" else (0.04, 0.06)
            box = (p[0] - hw * abs(n[1]), p[1] - hw * abs(n[0]), zc - hh,
                   p[0] + hw * abs(n[1]) + n[0] * t, p[1] + hw * abs(n[0]) + n[1] * t, zc + hh, "device")
            out.append({"kind": el["type"], "p": p, "n": n, "z": zc, "box": box})
    # ไม่มีผนัง (a porch, an open side — owner, 2 Dec «สายไฟจะไม่วางแบบนี้ จะวางยึดติดกับผนัง หรือเสาคอนกรีต»):
    # a device on a side with no wall goes on the face of the column at the nearer end of that side
    half = float(E["lib"]["C1"]["b"]) / 2
    for dv in out:
        px, py = dv["p"]
        if has_wall(E, k, px, py):
            continue
        rx0, ry0 = float(rm["x"]), float(rm["y"])
        rx1, ry1 = rx0 + float(rm["w"]), ry0 + float(rm["d"])
        nx, ny = dv["n"]
        if abs(ny) > 0.5:                                  # a side along x: the column at x0 or x1
            cxn = rx0 if abs(px - rx0) <= abs(px - rx1) else rx1
            sgn = 1.0 if cxn == rx0 else -1.0
            px, py = cxn + sgn * half, ry0 if abs(py - y0) < abs(py - y1) else ry1
            py += ny * min(half, 0.08)
            nx_, ny_ = sgn, 0.0
        else:
            cyn = ry0 if abs(py - ry0) <= abs(py - ry1) else ry1
            sgn = 1.0 if cyn == ry0 else -1.0
            px, py = rx0 if abs(px - x0) < abs(px - x1) else rx1, cyn + sgn * half
            px += nx * min(half, 0.08)
            nx_, ny_ = 0.0, sgn
        zc_ = dv["z"]
        hh = 0.06 if dv["kind"] == "switch" else 0.04
        dv.update(p=(px, py), n=(nx_, ny_), on_column=True,
                  box=(px - 0.06 * abs(ny_), py - 0.06 * abs(nx_), zc_ - hh,
                       px + 0.06 * abs(ny_) + nx_ * t, py + 0.06 * abs(nx_) + ny_ * t, zc_ + hh, "device"))
    return out


def has_wall(E, k, x, y, tol=0.12) -> bool:
    """Whether a wall stands on floor ``k`` under the point (x, y) of a room's side (its grid line)."""
    for wl in E["walls"]:
        if wl["floor"] != k:
            continue
        (ax, ay), (bx, by) = wl["p0"], wl["p1"]
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-9:
            continue
        t_ = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / (L * L)
        if -0.02 <= t_ <= 1.02:
            qx, qy = ax + (bx - ax) * t_, ay + (by - ay) * t_
            if math.hypot(x - qx, y - qy) <= tol + float(E["lib"]["C1"]["b"]) / 2:
                return True
    return False


def comm_points(E, rooms=None) -> list:
    """[(kind "tv"/"lan"/"tel", cable length m)] — the communication outlets (ระบบสื่อสาร) and the length of
    each one's home run to the panel's corner, along the floor (x + y), up a storey a floor, and 2 × 2.40 m
    in the walls (down to the outlet, up at the panel)."""
    rooms = rooms if rooms is not None else plan(E.get("_data"), E)
    if not rooms:
        return []
    sp_ = panel_spot(E, rooms) or {}
    px, py = float(sp_.get("x", 0.0)), float(sp_.get("y", 0.0))
    H = float(E.get("H") or 3.0)
    out = []
    tel = False
    for r in rooms:
        if not r.get("tv"):
            continue
        rm = r["room"]
        cx, cy = float(rm["x"]) + float(rm["w"]) / 2, float(rm["y"]) + float(rm["d"]) / 2
        L = abs(cx - px) + abs(cy - py) + r["floor"] * H + 2 * 2.40
        for _i in range(int(r["tv"])):
            out += [("tv", L), ("lan", L)]
        if not tel and r["kind"] == "living":
            out.append(("tel", L))
            tel = True
    return out


def panel_spot(E, rooms) -> dict:
    """Where the consumer unit hangs: on the front wall (the room's low-y face) of the first living /
    bed room with a door, 45 cm aside of that door, its bottom 1.50 m up: {"rec", "x", "y", "z"}."""
    from core import wanic_building as B
    for rec in rooms:                                  # one placed on the drawing first
        for el in rec.get("placed") or []:
            if el["type"] == "panel":
                x0, y0, x1, y1 = B.room_inner(E, rec["room"], rec["floor"])
                px = min(max(float(el["x"]), x0 + 0.25), x1 - 0.25)
                return {"rec": rec, "x": px, "y": y0, "z": rec["floor"] * E["H"] + H_PANEL}
    # always on a wall (owner 27 Dec «จุดนี้คืออะไร เก็บเข้ามุม หรือ เสาให้เรียบร้อย»): the unit hangs on the room's
    # front face, so that face must have a wall under it, clear of its doors and windows — an open carport or
    # porch side never holds it in the air beside a column
    for kinds, need_door in ((("living", "bed", "other"), True), (("living", "bed", "other", "pass"), True),
                             (("living", "bed", "other", "pass"), False), (("kitchen",), False)):
        for rec in rooms:
            rm, k = rec["room"], rec["floor"]
            if rec["kind"] not in kinds:
                continue
            doors = [op for op in E["openings"] if op["floor"] == k and op["type"] != "window"
                     and B._on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06)]
            if need_door and not doors:
                continue
            x0, y0, x1, _y1 = B.room_inner(E, rm, k)
            want = (float(doors[0]["op"]["x"]) - doors[0]["w"] / 2 - 0.45) if doors else x0 + 0.45
            px = panel_x(E, rm, k, x0, x1, want)
            if px is not None:
                return {"rec": rec, "x": px, "y": y0, "z": k * E["H"] + H_PANEL}
    for rec in rooms:                                  # no wall at all yet: the first room's front, at its corner
        if rec["kind"] != "wet":
            x0, y0, x1, _y1 = B.room_inner(E, rec["room"], rec["floor"])
            return {"rec": rec, "x": x0 + 0.25, "y": y0, "z": rec["floor"] * E["H"] + H_PANEL}
    return {}


def panel_x(E, rm, k, x0, x1, want, half=0.20):
    """The point of the room's front face nearest ``want`` where the consumer unit (``half`` either side) hangs
    on a wall: a wall under both its edges, 0.20 m clear of every door and window on that face. None: none."""
    from core import wanic_building as B
    yl = float(rm["y"])
    ops = [op for op in E["openings"] if op["floor"] == k and abs(float(op["op"]["y"]) - yl) < 0.07
           and float(rm["x"]) - 0.05 <= float(op["op"]["x"]) <= float(rm["x"]) + float(rm["w"]) + 0.05]
    lo, hi = x0 + half + 0.05, x1 - half - 0.05
    if hi < lo:
        return None
    n = int((hi - lo) / 0.05) + 1
    pts = sorted((lo + i * 0.05 for i in range(n)), key=lambda x: abs(x - want))
    for px in pts:
        if not (has_wall(E, k, px - half, yl, tol=0.02) and has_wall(E, k, px + half, yl, tol=0.02)):
            continue
        if any(abs(px - float(op["op"]["x"])) < op["w"] / 2 + half + 0.20 for op in ops):
            continue
        return px
    return None


def tap_spot(E, y_line, ny):
    """Where a garden tap goes on the outer-most outside wall facing ``ny`` (the front −1, the back +1; ``y_line``
    kept for the caller, the plan's edge on that side): the first stretch of an exterior wall of the ground floor clear of its openings (their width + 0.20 m each side),
    of the columns, and of the facade's trims; the riser's centre 2.5 cm off the wall's outer face. None: no wall."""
    from core import wanic_building as B
    s = E["settings"]
    sp = B.wall_spec(s, True)
    half = float(E["lib"]["C1"]["b"]) / 2
    trims = []
    data = E.get("_data")
    if data is not None and s.get("facade_kit"):
        try:
            from core import wanic_minimal as MN
            for pc in MN.pieces(data):
                if pc["kind"] == "porch_roof":
                    continue
                (px, py), (ux, uy) = pc["p0"], pc["u"]
                if abs(uy) > 0.5 or abs(py - y_line) > 0.6:
                    continue
                for b in pc.get("boxes") or []:
                    trims.append(tuple(sorted((px + ux * b[0], px + ux * b[1]))))
                if pc.get("ring"):
                    xs = [px + ux * q[0] for pts in pc["ring"] for q in pts]
                    trims.append((min(xs), max(xs)))
        except Exception:                             # noqa: BLE001
            trims = []
    best = None
    for wl in E["walls"]:
        if wl["floor"] != 0 or not wl.get("exterior"):
            continue
        (ax, ay), (bx, by) = wl["p0"], wl["p1"]
        if abs(ay - by) > 1e-6 or round(float(tuple(wl.get("out") or (0, 0))[1])) != ny:
            continue
        x0, x1 = sorted((ax, bx))
        blocked = [(x0 - 1, x0 + half + 0.20), (x1 - half - 0.20, x1 + 1)] + [(a - 0.15, b + 0.15) for a, b in trims]
        for sd, op in B._openings_on(wl["p0"], wl["p1"], wl["openings"]):
            w = B.opening_size(op, s)[0] if hasattr(B, "opening_size") else float(op.get("w") or 0.9)
            c = x0 + sd if ax <= bx else x1 - sd
            blocked.append((c - w / 2 - 0.20, c + w / 2 + 0.20))
        t_ = x0 + half + 0.20
        for a, b in sorted(blocked):
            if a > t_ + 0.06:
                break
            t_ = max(t_, b)
        if t_ > x1 - half - 0.20:
            continue
        outer = B.wall_offset(E, wl) + sp["t"] / 2 + sp["po"]
        cand = (t_ + 0.05, ay + ny * (outer + 0.025))
        key = (-ny * ay, cand[0])                     # the outer-most wall on that side, then its left end
        if best is None or key < best[0]:
            best = (key, cand)
    return None if best is None else best[1]


def install_members(data, E, rooms):
    """Switches, outlets, the consumer unit, water heaters, exhaust fans,
    supply and drain pipes, floor drains, the septic tank and grease trap,
    the water meter, the drain ring with its manholes, the walkway, the
    earth rod and the project sign — each where it is installed."""
    from core import wanic_building as B
    s, H = E["settings"], E["H"]
    out = []
    top = E["floors"][0]["rooms"]
    xs = [float(r["x"]) for r in top] + [float(r["x"]) + float(r["w"]) for r in top]
    ys = [float(r["y"]) for r in top] + [float(r["y"]) + float(r["d"]) for r in top]
    X0, Y0, X1, Y1 = min(xs), min(ys), max(xs), max(ys)
    drop = max(float(s.get("wet_drop") or 0.0), 0.0)
    panel_done = False
    main_supply = []          # points (x, y) where a room's supply leaves the slab
    soil_points = []
    room_drains = []          # the floor drain in the middle of each bathroom
    for rec in rooms:
        rm, k = rec["room"], rec["floor"]
        x0, y0, x1, y1 = B.room_inner(E, rm, k)
        z = k * H - (drop if rec["kind"] == "wet" else 0.0)
        rname = rm.get("name") or "ห้อง"
        doors = [op for op in E["openings"] if op["floor"] == k and op["type"] != "window"
                 and B._on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06)]
        hz = H_OUTLET_WET if rec["kind"] in ("wet", "kitchen") else H_OUTLET
        devs = [b_ for d_ in room_devices(E, rec) for b_ in device_parts(d_)]
        g = _box(B, f"สวิตช์ {rec['switches']} · เต้ารับ {rec['outlets']} ชุด · {rname}",
                 "outlet", devs, [("สวิตช์", f"{rec['switches']} ชุด สูง {H_SWITCH:.2f} ม."),
                                  ("เต้ารับคู่มีกราวด์", f"{rec['outlets']} ชุด สูง {hz:.2f} ม."),
                                  ("มาตรฐาน", "วสท. 2001"), ("รายการ BOQ", "หมวด 12 งานไฟฟ้า")],
                 "IfcOutlet")
        if g is not None:
            out.append((g, "outlet"))
        # the consumer unit by the first door of the first living/bed room
        spot = panel_spot(E, rooms)
        if not panel_done and spot and spot["rec"] is rec:
            px = spot["x"]
            g = _box(B, "ตู้ควบคุมไฟฟ้า (Consumer Unit)", "panel",
                     [(px - 0.20, y0, z + H_PANEL, px + 0.20, y0 + 0.11, z + H_PANEL + 0.40, "panel")],
                     [("ชนิด", "ตู้คอนซูมเมอร์ยูนิต พร้อมเมนเบรกเกอร์และกันดูด"),
                      ("ติดตั้ง", f"ขอบล่างสูง {H_PANEL:.2f} ม."), ("รายการ BOQ", "หมวด 12")],
                     "IfcElectricDistributionBoard")
            if g is not None:
                out.append((g, "panel"))
                rod = (px, Y0 - 0.80)
                gl_ = float(E.get("GL", 0.0))
                g = _box(B, "หลักดิน 5/8\" × 2.40 ม.", "ground_rod",
                         [(rod[0] - 0.008, rod[1] - 0.008, gl_ - 2.40, rod[0] + 0.008,
                           rod[1] + 0.008, gl_ + 0.05, "rod")],
                         [("ชนิด", "หลักดินทองแดง 5/8\" ยาว 2.40 ม."), ("รายการ BOQ", "หมวด 12")],
                         "IfcElectricDistributionBoard")
                if g is not None:
                    out.append((g, "ground_rod"))
                panel_done = True
        # wet rooms: water heater, exhaust fan, floor drain
        if rec["kind"] in ("wet", "kitchen"):
            boxes = []
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            zc = B.soffit_z(E, rm, k) - 0.009
            boxes.append((cx - 0.13, cy - 0.13, zc - 0.03, cx + 0.13, cy + 0.13, zc, "device"))
            if rec["kind"] == "wet":
                boxes.append((x1 - 0.30, y1 - 0.10, z + H_HEATER, x1 - 0.05, y1,
                              z + H_HEATER + 0.35, "device"))
                fd = (cx, cy)
                boxes.append((fd[0] - 0.06, fd[1] - 0.06, z - 0.005, fd[0] + 0.06,
                              fd[1] + 0.06, z + 0.002, "drain"))
            g = _box(B, f"พัดลมระบายอากาศ{' เครื่องทำน้ำอุ่น ฟลอร์เดรน' if rec['kind'] == 'wet' else ''}"
                        f" · {rname}", "fan", boxes,
                     [("พัดลมระบายอากาศ", "8 นิ้ว ติดฝ้า"),
                      ("เครื่องทำน้ำอุ่น", f"สูง {H_HEATER:.2f} ม. วงจรเฉพาะ" if rec["kind"] == "wet" else "-"),
                      ("ฟลอร์เดรน", "Ø 2\" กันกลิ่น" if rec["kind"] == "wet" else "-"),
                      ("รายการ BOQ", "หมวด 11 / 12 / 13")])
            if g is not None:
                out.append((g, "fan"))
            main_supply.append(((x0 + x1) / 2, y0 if abs(y0 - Y0) < abs(y1 - Y1) else y1, k))
            if rec["kind"] == "wet":
                soil_points.append(((x0 + x1) / 2, (y0 + y1) / 2))
                room_drains.append(((x0 + x1) / 2, (y0 + y1) / 2, k))
    # fixtures: the supply riser up the wall behind each one (kept off the
    # beams), the drains laid out with the septic tank below
    gl = float(E.get("GL", 0.0))
    gb_h = float(s.get("gb_h", 0.4) or 0.4)
    z_sup = -(gb_h + 0.06)              # under the ground beams, never in them
    G = B.Grid(E)
    # the beam lines as built (a beam off the grid too — 29 Dec, a shower riser stood up through one)
    bl_x = sorted({round(float(b["p0"][0]), 3) for b in E["beams"]
                   if abs(float(b["p0"][0]) - float(b["p1"][0])) < 1e-6} | set(G.xs))
    bl_y = sorted({round(float(b["p0"][1]), 3) for b in E["beams"]
                   if abs(float(b["p0"][1]) - float(b["p1"][1])) < 1e-6} | set(G.ys))
    beam_clear = float(E["lib"]["C1"]["b"]) / 2 + 0.06

    def off_beams(px, py, nx, ny):
        """Slide a riser into the room until it clears every beam line."""
        for _ in range(4):
            near = [g for g in bl_x if abs(px - g) < beam_clear] if abs(nx) > 0.5 else \
                [g for g in bl_y if abs(py - g) < beam_clear]
            if not near:
                break
            if abs(nx) > 0.5:
                px = near[0] + math.copysign(beam_clear, nx)
            else:
                py = near[0] + math.copysign(beam_clear, ny)
        # …and of the beam lines the other way (29 Dec: a riser stood up through a ground beam along its wall)
        for _ in range(2):
            if abs(nx) > 0.5:
                near = [g for g in bl_y if abs(py - g) < beam_clear]
                if near:
                    py = near[0] + math.copysign(beam_clear, (py - near[0]) or 1.0)
            else:
                near = [g for g in bl_x if abs(px - g) < beam_clear]
                if near:
                    px = near[0] + math.copysign(beam_clear, (px - near[0]) or 1.0)
        return px, py
    risers = []                       # (x, y, z top, label)
    ceil_legs = []                    # an upper fitting's supply: from its wall riser in the ceiling void below
    fx_pts = []                       # (fixture entry, outlet (x, y), back normal)
    for e in E["fixtures"]:
        fx = e["fx"]
        x, y = float(fx["x"]), float(fx["y"])
        z = e["floor"] * H
        rm = B.room_at(E["floors"][e["floor"]]["rooms"], x, y)
        spec = CAT.SANITARY.get(fx.get("type"))
        dep = float(spec[4]) if spec else 0.4
        u = B._fixture_frame(fx, rm, 0, 0)
        n = (-u[1], u[0])
        back = (x - n[0] * (dep / 2 - 0.04) + u[0] * 0.15, y - n[1] * (dep / 2 - 0.04) + u[1] * 0.15)
        if fx.get("type") in SUPPLY_TYPES:
            bx_, by_ = off_beams(back[0], back[1], n[0], n[1])
            up_ = wall_spot(E, bx_, by_, range(e["floor"])) if e["floor"] > 0 else None
            if up_ is not None:                       # up a wall of the storeys below, then in the ceiling void
                zc_ = e["floor"] * H - under_beams(E, e["floor"], 0.06)
                risers.append((up_[0], up_[1], zc_, fx.get("type")))
                ceil_legs += square_path(up_, (bx_, by_), zc_) + [((bx_, by_, zc_), (bx_, by_, z + 0.55))]
            else:
                risers.append((bx_, by_, z + 0.55, fx.get("type")))
        fx_pts.append((e, (x, y), n))
    for (px, py, k) in room_drains:
        fx_pts.append(({"floor": k, "fx": {"type": "FD"}}, (px, py), None))
    # the water heaters and kitchen sinks of rooms without fittings placed
    for (x, y, k) in main_supply:
        if not any(math.hypot(x - r[0], y - r[1]) < 0.6 for r in risers):
            ny = 1.0 if (y - Y0) < (Y1 - y) else -1.0
            px, py = off_beams(x, y + ny * 0.05, 0.0, ny)
            up_ = wall_spot(E, px, py, range(k)) if k > 0 else None
            if up_ is not None:
                zc_ = k * H - under_beams(E, k, 0.06)
                risers.append((up_[0], up_[1], zc_, "room"))
                ceil_legs += square_path(up_, (px, py), zc_) + [((px, py, zc_), (px, py, k * H + 0.55))]
            else:
                risers.append((px, py, k * H + 0.55, "room"))
    d_off = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    half_c = float(E["lib"]["C1"]["b"]) / 2
    # garden taps on the outside walls, front and back, 0.60 m up — tight on the wall's face, clear of the
    # doors, the windows and the facade's trims (owner 18 Dec image 449 «ทาสี และเก็บวัสดุ ก๊อกน้ำ ท่อ ไม่ให้ยืนออกมา»)
    taps = []
    for yy, ny in ((Y0 - half_c - 0.08, -1), (Y1 + half_c + 0.08, 1)):
        tx = X0 + min(1.0, (X1 - X0) / 3)
        spot = tap_spot(E, Y0 if ny < 0 else Y1, ny)
        if spot is not None:
            tx, yy = spot
        taps.append((tx, yy, ny))
        risers.append((tx, yy, 0.60, "tap"))
    supply = supply_routes(risers, (X0, Y0, X1, Y1), half_c, d_off, z_sup, gl)
    supply["legs"] += ceil_legs
    meter = supply["meter"]
    tbx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    chrome = {"color": (0.80, 0.82, 0.85)}
    from core import wanic_paint as PA
    sch = PA.scheme(s) or {}
    paint_ = {"color": tuple(sch.get("wall") or (0.93, 0.93, 0.91)), "mat": "ท่อทาสีตามผนัง"}
    for tx, ty, ny in taps:
        # the riser up the wall to the tap, painted as the wall (a sleeve of paint over the blue PVC)
        tbx.box(tx - 0.017, tx + 0.017, ty - 0.017, ty + 0.017, gl, 0.57, paint_)
        tbx.box(tx - 0.03, tx + 0.03, ty - 0.03, ty + 0.03, 0.57, 0.63, chrome)
        tbx.box(tx - 0.012, tx + 0.012, min(ty, ty + ny * 0.10), max(ty, ty + ny * 0.10),
                0.58, 0.61, chrome)
        tbx.box(tx - 0.012, tx + 0.012, ty + ny * 0.088 - 0.012, ty + ny * 0.088 + 0.012,
                0.52, 0.60, chrome)
    g = tbx.group(f"ก๊อกสนาม {len(taps)} จุด", "structure", "tap", "ก๊อกสนาม", "IfcValve")
    if g is not None:
        g.ext[B.EXT_KEY]["info"] = [["ชนิด", "ก๊อกสนาม Ø ½\" ทองเหลืองชุบโครเมียม"],
                                    ["ติดตั้ง", "ผนังภายนอก สูง 0.60 ม."],
                                    ["จำนวน", f"{len(taps)} จุด"], ["รายการ BOQ", "หมวด 11"]]
        out.append((g, "tap"))
    stub = supply["stub"]
    g = _box(B, "มาตรวัดน้ำ Ø ½\" พร้อมบ่อ และท่อวางรอเชื่อมประปา", "meter",
             [(meter[0] - 0.20, meter[1] - 0.15, gl - 0.30, meter[0] + 0.20, meter[1] + 0.15,
               gl + 0.05, "concrete"),
              (meter[0] - 0.08, meter[1] - 0.05, gl + 0.05, meter[0] + 0.08, meter[1] + 0.05,
               gl + 0.15, "meter"),
              (stub[0] - 0.035, stub[1] - 0.035, gl - 0.335, stub[0] + 0.035, stub[1] + 0.035,
               gl - 0.265, "post")],
             [("ชนิด", "มาตรวัดน้ำ ½\" พร้อมประตูน้ำ"),
              ("ท่อวางรอ", "ท่อ PVC Ø ¾\" ยื่นจากมาตร 1.00 ม. อุดปลาย (Cap) รอเชื่อมท่อประปาสาธารณะ"),
              ("รายการ BOQ", "หมวด 11")], "IfcFlowMeter")
    if g is not None:
        out.append((g, "meter"))
    # septic tank by the first bathroom, beyond the drain ring
    tank = None
    if soil_points:
        sx, sy = soil_points[0]
        far = half_c + d_off + TANK_RING
        tank = tank_spot((sx, sy), (X0, Y0, X1, Y1), far, pool_keepout(data))
        from core import wanic_sanitary as SAN
        st_ = SAN.design(data)["septic"]
        for g, kind in septic_members(B, tank, (X0, Y0, X1, Y1), half_c, d_off, gl,
                                      ring_holes(E, s),
                                      f"{st_['size']} ม. ({st_['litres']:,} ลิตร / {st_['users']} คน)"
                                      + (f" × {st_['count']} ถัง" if st_["count"] > 1 else "")):
            out.append((g, kind))
    vents = []
    soil, grey = drain_routes(E, fx_pts, tank, (X0, Y0, X1, Y1), half_c, d_off, vents)
    # ไม่เจาะเสา (owner 29 Dec «ท่อน้ำดี น้ำเสีย จะไม่เจาะผ่านเสา ให้ใช้ข้องอ 90 องศา หรือโค้งแทน»): a run that would
    # pass through a column, a stump or a footing goes round it with 90° elbows, still falling
    posts = structure_boxes(E)
    soil, grey, vents = (round_structure(soil, 100.0, posts), round_structure(grey, 55.0, posts),
                         round_structure(vents, 40.0, posts))
    # the supply jogs (C) round every drain it would touch; drains keep their fall
    others = [(soil, 100.0), (grey, 55.0), (vents, 40.0)]
    if tank is not None:
        others.append((treated_route(tank, (X0, Y0, X1, Y1), gl, ring_holes(E, s)), 100.0))
    sup_legs, jogs = avoid_clashes(round_structure(supply["legs"], 20.0, posts), 20.0, others)
    g = _pipes_group(B, sup_legs, 20.0, COL["supply"],
                     "ท่อประปา PVC Ø ½\" (เมนจากมาตร ใต้ถุน และท่อขึ้นทุกจุดใช้น้ำ)", "pipe_supply",
                     [("ชนิด", "ท่อ PVC ชั้น 13.5 Ø ½\" (เมน Ø ¾\") พร้อมข้อต่อทุกจุดเลี้ยว"),
                      ("แนวท่อ", f"ใต้คานคอดิน (ระดับ {z_sup:+.2f}) ไม่ฝังในคาน · ใต้ดิน ลึก 0.30 ม."
                                 " ช่วงนอกอาคาร"),
                      ("จุดใช้น้ำ", f"{len(risers)} จุด (สุขภัณฑ์ ห้องน้ำ ครัว ก๊อกสนาม)"),
                      ("ความยาว", f"{sum(math.dist(a_, b_) for a_, b_ in sup_legs):.2f} ม."),
                      ("หลบท่ออื่น", f"{jogs} จุด (ดัดหลบรูปตัว C ด้วยข้องอ 4 ตัว)" if jogs else "ไม่มีจุดตัด"),
                      ("สีท่อ", "ฟ้า (ท่อประปา)"),
                      ("รายการ BOQ", "หมวด 11")], fittings=True)
    if g is not None:
        out.append((g, "pipe_supply"))
    tank_ends = [b_ for a_, b_ in soil if tank is not None and
                 abs(math.hypot(b_[0] - tank[0], b_[1] - tank[1]) - TANK_R) < 0.02]
    for legs, D, name, kind, info in (
            (soil, 100.0, "ท่อโสโครก PVC Ø 4\" ลาด 1:100 (ส้วม → บ่อตรวจ → ถังบำบัด)", "pipe_drain",
             [("ชนิด", "ท่อโสโครก PVC ชั้น 8.5 Ø 4\" ลาดเอียง 1:100 ข้อต่อทุกจุดเลี้ยว"),
              ("แนวท่อ", "ใต้ดิน ใต้ท่อระบายน้ำรอบอาคาร ผ่านบ่อตรวจ ลาด 1:100 ลงท่อเข้าถังบำบัดพอดี"
                         " (ลึก 0.75 ม.) ไม่ตัดกับท่ออื่น"),
              ("ข้อต่อ", "ข้องอ 90°/สามทาง Y ทุกจุดเลี้ยว ข้อต่อตรงทุก 4 ม. ข้อต่อเข้าถัง"),
              ("สีท่อ", "เทา (ท่อระบายน้ำ/โสโครก)"),
              ("รายการ BOQ", "หมวด 11")]),
            (grey, 55.0, "ท่อน้ำทิ้ง PVC Ø 2\" ลาด 1:100 (อ่าง ฝักบัว ฟลอร์เดรน → บ่อพัก)",
             "pipe_drain",
             [("ชนิด", "ท่อน้ำทิ้ง PVC ชั้น 8.5 Ø 2\" ลาดเอียง 1:100 ข้อต่อทุกจุดเลี้ยว"),
              ("แนวท่อ", "ใต้คานคอดิน ลงบ่อพัก/ท่อระบายน้ำรอบอาคาร"),
              ("รายการ BOQ", "หมวด 11")]),
            (vents, 55.0, "ท่ออากาศ PVC Ø 2\" (ท่อโสโครก → ออกผนังใต้ชายคา)", "pipe_drain",
             [("ชนิด", "ท่ออากาศ PVC ชั้น 8.5 Ø 2\" (ครึ่งหนึ่งของท่อโสโครก Ø 4\") ต่อจากท่อโสโครกด้วยสามทาง Y"),
              ("แนวท่อ", "ขึ้นชิดผนังภายนอกด้านใน พ้นหน้าต่าง ประตู และเสา ใต้คานหลังคา ออกผนังด้านข้างอาคาร "
                         "ปลายงอคว่ำใต้ชายคา ติดหัวกันแมลง (มาตรฐานงานสุขาภิบาล ข้อ 4.2)"),
              ("รายการ BOQ", "หมวด 11")])):
        g = _pipes_group(B, legs, D, COL["soil" if D > 80 or legs is vents else "drain"], name, kind, info,
                         fittings=True, sockets_at=tank_ends if D > 80 else ())
        if g is not None:
            out.append((g, kind))
    # grease trap outside each kitchen
    for rec in rooms:
        if rec["kind"] != "kitchen":
            continue
        rm = rec["room"]
        cx = float(rm["x"]) + float(rm["w"]) / 2
        far = half_c + d_off + 0.70
        gy = Y1 + far if float(rm["y"]) + float(rm["d"]) >= Y1 - 1e-6 else Y0 - far
        keep_ = pool_keepout(data)
        if not clear_of_pool((cx, gy), 0.36, keep_):  # never by the pool (16 Dec): the nearest clear spot
            cx, gy = tank_spot((cx, float(rm["y"]) + float(rm["d"]) / 2), (X0, Y0, X1, Y1), far, keep_, 0.36)
        g = _box(B, "บ่อดักไขมันสำเร็จรูป", "grease",
                 [(cx - 0.25, gy - 0.25, gl - 0.60, cx + 0.25, gy + 0.25, gl + 0.05, "tank")],
                 [("ชนิด", "บ่อดักไขมันสำเร็จรูป"), ("รายการ BOQ", "หมวด 11")], "IfcInterceptor")
        if g is not None:
            out.append((g, "grease"))
    # outside: the walkway and the drain ring follow the building's own
    # outline (L, T, U …), from the outer face of the columns
    for g, kind in outside_members(E, s):
        out.append((g, kind))
    g = grass_member(data, E, s)
    if g is not None:
        out.append((g, "grass"))
    # beside the house, not in front of its door (owner's sample house, 16 Dec: the board hid the porch)
    sx, sy = X0 - 3.5, Y0 - 6.0
    g = _box(B, "ป้ายประชาสัมพันธ์โครงการ 1.20×2.40 ม.", "sign",
             [(sx - 0.05, sy - 0.05, gl, sx + 0.05, sy + 0.05, gl + 2.80, "post"),
              (sx + 2.35, sy - 0.05, gl, sx + 2.45, sy + 0.05, gl + 2.80, "post"),
              (sx - 0.05, sy + 0.05, gl + 1.60, sx + 2.45, sy + 0.08, gl + 2.80, "sign")],
             [("ชนิด", "ป้ายโครงการ"), ("รายการ BOQ", "หมวด 15 งานอื่นๆ")], "IfcSign")
    if g is not None:
        out.append((g, "sign"))
    return out


def _rect_union_cells(rects, holes):
    """Cells of the rectilinear region (union of ``rects``) less the union
    of ``holes``, merged into strips: [(x0, y0, x1, y1)] that never
    overlap — the walkway as tidy slabs meeting edge to edge."""
    xs = sorted({v for r in rects + holes for v in (r[0], r[2])})
    ys = sorted({v for r in rects + holes for v in (r[1], r[3])})

    def inside(rs, x, y):
        return any(r[0] < x < r[2] and r[1] < y < r[3] for r in rs)
    rows = []
    for j in range(len(ys) - 1):
        cy = (ys[j] + ys[j + 1]) / 2
        run = None
        for i in range(len(xs) - 1):
            cx = (xs[i] + xs[i + 1]) / 2
            on = inside(rects, cx, cy) and not inside(holes, cx, cy)
            if on and run is None:
                run = xs[i]
            if not on and run is not None:
                rows.append((run, ys[j], xs[i], ys[j + 1]))
                run = None
        if run is not None:
            rows.append((run, ys[j], xs[-1], ys[j + 1]))
    # merge identical runs of neighbouring rows
    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    out = []
    for r in rows:
        if out and abs(out[-1][0] - r[0]) < 1e-9 and abs(out[-1][2] - r[2]) < 1e-9 \
                and abs(out[-1][3] - r[1]) < 1e-9:
            out[-1] = (out[-1][0], out[-1][1], out[-1][2], r[3])
        else:
            out.append(r)
    return out


def _outline(rects):
    """The outer boundary of a union of rectangles as axis-aligned
    segments [((x0, y0), (x1, y1))], one per straight run."""
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})

    def inside(x, y):
        return any(r[0] - 1e-9 <= x <= r[2] + 1e-9 and r[1] - 1e-9 <= y <= r[3] + 1e-9
                   for r in rects)
    e = 1e-4
    segs = []
    for y in ys:
        for a, b in zip(xs, xs[1:]):
            m = (a + b) / 2
            if inside(m, y + e) != inside(m, y - e):
                segs.append(((a, y), (b, y)))
    for x in xs:
        for a, b in zip(ys, ys[1:]):
            m = (a + b) / 2
            if inside(x + e, m) != inside(x - e, m):
                segs.append(((x, a), (x, b)))
    # join collinear neighbours
    merged = True
    while merged:
        merged = False
        for i in range(len(segs)):
            for j in range(len(segs)):
                if i == j:
                    continue
                (a, b), (c, d) = segs[i], segs[j]
                if b == c and ((a[0] == b[0] == d[0]) or (a[1] == b[1] == d[1])):
                    segs[i] = (a, d)
                    segs.pop(j)
                    merged = True
                    break
            if merged:
                break
    return segs


def _close_notches(rects, gap=3.0):
    """Fill the narrow gaps between rectangles (a courtyard notch the
    drain ring would otherwise run into and straight back out of: two
    pipes side by side for nothing) — the ring crosses the notch's mouth."""
    fill = []
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            ox0, ox1 = max(a[0], b[0]), min(a[2], b[2])
            oy0, oy1 = max(a[1], b[1]), min(a[3], b[3])
            if ox1 - ox0 > 0.1:
                g0, g1 = (a[3], b[1]) if a[3] <= b[1] else (b[3], a[1])
                if 1e-6 < g1 - g0 < gap:
                    fill.append((ox0, g0, ox1, g1))
            if oy1 - oy0 > 0.1:
                g0, g1 = (a[2], b[0]) if a[2] <= b[0] else (b[2], a[0])
                if 1e-6 < g1 - g0 < gap:
                    fill.append((g0, oy0, g1, oy1))
    return rects + fill


GRASS = (0.36, 0.62, 0.26)
GRASS_MARGIN = 6.0                                 # m round the building when there is no lot


def grass_member(data, E, s):
    """ดินเดิมปลูกหญ้า (owner, 2 Dec «สร้างเลเยอร์ดินขึ้นมา ปลูกหญ้าสีเขียว ผู้ใช้จะได้รู้ว่าระดับดินเดิมอยู่จุดไหน»):
    a green lawn at the original ground level (GL) over the whole lot from the deed — or 6 m round the
    building without one — less the building and its walkway; its own layer «ดินเดิม (หญ้า)»."""
    from core import wanic_building as B
    from core import wanic_site as SI
    from PySide6.QtGui import QVector3D
    from core.group import Group
    from core.mesh import Mesh
    if not E["floors"] or not E["floors"][0]["rooms"]:
        return None
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    w = max(float(s.get("walk_w", 1.0) or 0.0), 0.0)
    rooms = E["floors"][0]["rooms"]
    holes = [(float(r["x"]) - half - w, float(r["y"]) - half - w,
              float(r["x"]) + float(r["w"]) + half + w, float(r["y"]) + float(r["d"]) + half + w) for r in rooms]
    from core import wanic_carport as CP                # the lawn round the car port too, not under its floor
    cpl = CP.layout(data)
    if cpl is not None:
        holes.append((cpl["x0"], cpl["y0"], cpl["x0"] + cpl["W"], cpl["y0"] + cpl["D"]))
    from core import wanic_pool as PL                   # no grass under the pool and its deck (พูลวิลล่า)
    if PL.lawn_hole(data):
        holes.append(PL.lawn_hole(data))
    lot = None
    try:
        lot = SI.lot_of(data)
    except Exception:                                  # noqa: BLE001 - no lot: the margin round the building
        lot = None
    if lot and len(lot) >= 3:
        poly = [(float(p[0]), float(p[1])) for p in lot]
    else:
        X0 = min(h[0] for h in holes) - GRASS_MARGIN
        Y0 = min(h[1] for h in holes) - GRASS_MARGIN
        X1 = max(h[2] for h in holes) + GRASS_MARGIN
        Y1 = max(h[3] for h in holes) + GRASS_MARGIN
        poly = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    xs_p = [p[0] for p in poly]
    ys_p = [p[1] for p in poly]
    # cells on the holes' edges and a 2 m grid, each clipped to the lot (convex pieces), the holes left out
    xs = sorted({min(xs_p), max(xs_p)} | {v for h in holes for v in (h[0], h[2])} |
                {min(xs_p) + 2.0 * k for k in range(int((max(xs_p) - min(xs_p)) / 2.0) + 1)})
    ys = sorted({min(ys_p), max(ys_p)} | {v for h in holes for v in (h[1], h[3])} |
                {min(ys_p) + 2.0 * k for k in range(int((max(ys_p) - min(ys_p)) / 2.0) + 1)})
    area2 = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                for i in range(len(poly)))
    ccw = poly if area2 > 0 else poly[::-1]
    pieces = B._convex_pieces(ccw)
    z = float(E.get("GL", 0.0)) - 0.055                # just under the walkway's top: the original ground
    mesh = Mesh()
    area = 0.0
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            cx_, cy_ = (xa + xb) / 2, (ya + yb) / 2
            if any(h[0] - 1e-6 <= cx_ <= h[2] + 1e-6 and h[1] - 1e-6 <= cy_ <= h[3] + 1e-6 for h in holes):
                continue
            for pc in pieces:
                cell = B._clip2([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], pc)
                if len(cell) < 3:
                    continue
                f = mesh.add_face([QVector3D(x_, y_, z) for x_, y_ in cell])
                if f is not None:
                    f.attrs.update({"color": GRASS})
                area += abs(sum(cell[i][0] * cell[(i + 1) % len(cell)][1] - cell[(i + 1) % len(cell)][0] *
                                cell[i][1] for i in range(len(cell)))) / 2
    if not mesh.faces:
        return None
    for e in getattr(mesh, "edges", []) or []:
        try:
            e.soft = True                              # a lawn, not a grid of lines
        except AttributeError:
            pass
    g = Group(mesh, name=f"ดินเดิม (หญ้า) ระดับ GL · {area:,.1f} ตร.ม.")
    g.material = {"color": GRASS}
    g.ifc = {"class": "IfcGeographicElement", "name": "ดินเดิม (หญ้า)"}
    g = B._tag(g, "structure", "grass", "ดินเดิม (หญ้า)",
               [("ชนิด", "ระดับดินเดิม (GL) ปลูกหญ้า"), ("ระดับ", f"{float(E.get('GL', 0.0)):+.2f} ม."),
                ("พื้นที่", f"{area:,.2f} ตร.ม."),
                ("หมายเหตุ", "ซ่อน/แสดงได้ที่เลเยอร์ «ดินเดิม (หญ้า)» — ฐานราก ตอม่อ ท่อ อยู่ใต้ระดับนี้")])
    return g


def outside_members(E, s):
    """The walkway (ทางเท้า ค.ส.ล.) round the building, ``walk_w`` wide from
    the outer face of the columns, and the drain ring (ท่อระบายน้ำ ค.ส.ล.
    Ø 0.30 ม.) ``drain_off`` out from that face, with a manhole (บ่อพัก)
    at every corner and at most every 6 ม.; the pipes run between the
    manholes' walls — nothing passes through anything else."""
    from core import wanic_building as B
    from core import wanic_profiles as P
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    base = [(float(r["x"]), float(r["y"]), float(r["x"]) + float(r["w"]),
             float(r["y"]) + float(r["d"])) for r in rooms]
    out = []
    w = max(float(s.get("walk_w", 1.0) or 0.0), 0.0)
    face = [(a - half, b - half, c + half, d + half) for a, b, c, d in base]
    if w > 0.05:
        grow = [(a - w, b - w, c + w, d + w) for a, b, c, d in face]
        cells = _rect_union_cells(grow, face)
        gl = float(E.get("GL", 0.0))
        boxes = [(x0, y0, gl - 0.15, x1, y1, gl - 0.05, "concrete") for x0, y0, x1, y1 in cells]
        area = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in cells)
        g = _box(B, f"ทางเท้ารอบอาคาร ค.ส.ล. กว้าง {w:.2f} ม. หนา 0.10 ม.", "walkway", boxes,
                 [("ชนิด", "ทางเท้า ค.ส.ล. ลาดออกจากอาคาร 1:50"),
                  ("กว้าง", f"{w:.2f} ม. จากผิวนอกเสา"), ("พื้นที่", f"{area:.2f} ตร.ม."),
                  ("รายการ BOQ", "หมวด 14 งานภายนอก")], "IfcSlab")
        if g is not None:
            out.append((g, "walkway"))
    d = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    ring = _outline(_close_notches([(a - d, b - d, c + d, e_ + d) for a, b, c, e_ in face]))
    if not ring:
        return out
    mh = 0.60                                    # บ่อพัก 0.60 × 0.60 ม.
    gl = float(E.get("GL", 0.0))
    zc = gl - 0.45
    holes = []
    pipes = []
    for (a, b) in ring:
        L = math.dist(a, b)
        n = max(1, math.ceil(L / 6.0 - 1e-9))
        pts = [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
        for p in pts:
            if not any(math.dist(p, q) < 1e-6 for q in holes):
                holes.append(p)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        for p, q in zip(pts, pts[1:]):
            e_ = mh / 2 + 0.10                      # to the manhole's outer face
            p2 = (p[0] + ux * e_, p[1] + uy * e_, zc)
            q2 = (q[0] - ux * e_, q[1] - uy * e_, zc)
            if math.dist(p2, q2) > 0.05:
                pipes.append([p2, q2])
    for i, path in enumerate(pipes):
        g = P.build_member({"family": "pipe", "params": {"D": 300.0, "t": 40.0},
                            "path": path, "anchor": "c", "ifc": "IfcPipeSegment",
                            "name": f"ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. · ยาว {math.dist(path[0], path[1]):.2f} ม."})
        if isinstance(g, str) or g is None:
            continue
        g.material = {"color": COL["concrete"]}
        B._tag(g, "structure", "drain_pipe", "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม.",
               [("ชนิด", "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. (มอก. 128)"),
                ("ระยะจากอาคาร", f"{d:.2f} ม. จากผิวนอกเสา"),
                ("ความยาว", f"{math.dist(path[0], path[1]):.2f} ม."),
                ("รายการ BOQ", "หมวด 14 งานภายนอก")])
        out.append((g, "drain_pipe"))
    boxes = []
    for (hx, hy) in holes:
        t = 0.10
        z0, z1 = gl - 1.05, gl - 0.05               # a 0.30 m silt sump under the pipes
        boxes += [(hx - mh / 2 - t, hy - mh / 2 - t, z0, hx + mh / 2 + t, hy - mh / 2, z1, "concrete"),
                  (hx - mh / 2 - t, hy + mh / 2, z0, hx + mh / 2 + t, hy + mh / 2 + t, z1, "concrete"),
                  (hx - mh / 2 - t, hy - mh / 2, z0, hx - mh / 2, hy + mh / 2, z1, "concrete"),
                  (hx + mh / 2, hy - mh / 2, z0, hx + mh / 2 + t, hy + mh / 2, z1, "concrete"),
                  (hx - mh / 2, hy - mh / 2, z0, hx + mh / 2, hy + mh / 2, z0 + 0.10, "concrete"),
                  (hx - mh / 2, hy - mh / 2, z1 - 0.04, hx + mh / 2, hy + mh / 2, z1, "drain")]
    g = _box(B, f"บ่อพัก ค.ส.ล. 0.60×0.60 ม. พร้อมฝาตะแกรง {len(holes)} บ่อ", "manhole", boxes,
             [("ชนิด", "บ่อพัก ค.ส.ล. ภายใน 0.60×0.60 ม. ผนังหนา 0.10 ม. ฝาตะแกรงเหล็ก"),
              ("จำนวน", f"{len(holes)} บ่อ — ทุกมุม และทุกระยะไม่เกิน 6 ม."),
              ("รายการ BOQ", "หมวด 14 งานภายนอก")], "IfcDistributionChamberElement")
    if g is not None:
        out.append((g, "manhole"))
    of = outfall(E, s)
    if of:
        for p_, q_, nm in ((of["start"], of["mh"], "จากบ่อพักรอบอาคารถึงบ่อพักสุดท้าย"),
                           (of["mh"], of["end"], "จากบ่อพักสุดท้ายลงท่อระบายน้ำสาธารณะ")):
            L_ = math.dist(p_, q_)
            ux, uy = (q_[0] - p_[0]) / L_, (q_[1] - p_[1]) / L_
            e_ = mh / 2 + 0.10
            path = [(p_[0] + ux * e_, p_[1] + uy * e_, zc - 0.05),
                    (q_[0] - (ux * e_ if q_ is of["mh"] else 0.0), q_[1] - (uy * e_ if q_ is of["mh"] else 0.0), zc - 0.12)]
            g = P.build_member({"family": "pipe", "params": {"D": 300.0, "t": 40.0}, "path": path, "anchor": "c",
                                "ifc": "IfcPipeSegment",
                                "name": f"ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. {nm} · ยาว {math.dist(path[0], path[1]):.2f} ม."})
            if isinstance(g, str) or g is None:
                continue
            g.material = {"color": COL["concrete"]}
            B._tag(g, "structure", "drain_pipe", "ท่อระบายน้ำออกนอกที่ดิน",
                   [("ชนิด", "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. ลาด 1:200"), ("แนว", nm),
                    ("รายการ BOQ", "หมวด 14 งานภายนอก")])
            out.append((g, "drain_pipe"))
        hx, hy = of["mh"]
        t = 0.10
        z0, z1 = gl - 1.15, gl - 0.05
        boxes = [(hx - mh / 2 - t, hy - mh / 2 - t, z0, hx + mh / 2 + t, hy - mh / 2, z1, "concrete"),
                 (hx - mh / 2 - t, hy + mh / 2, z0, hx + mh / 2 + t, hy + mh / 2 + t, z1, "concrete"),
                 (hx - mh / 2 - t, hy - mh / 2, z0, hx - mh / 2, hy + mh / 2, z1, "concrete"),
                 (hx + mh / 2, hy - mh / 2, z0, hx + mh / 2 + t, hy + mh / 2, z1, "concrete"),
                 (hx - mh / 2, hy - mh / 2, z0, hx + mh / 2, hy + mh / 2, z0 + 0.10, "concrete"),
                 (hx - mh / 2, hy - mh / 2, z1 - 0.04, hx + mh / 2, hy + mh / 2, z1, "drain")]
        g = _box(B, "บ่อพักสุดท้าย ค.ส.ล. 0.60×0.60 ม. ก่อนลงท่อสาธารณะ", "manhole", boxes,
                 [("ชนิด", "บ่อพัก ค.ส.ล. ภายใน 0.60×0.60 ม. ฝาตะแกรงเหล็ก — เก็บตัวอย่าง/ดักตะกอนก่อนระบายออก"),
                  ("ตำแหน่ง", "ในเขตที่ดิน ห่างแนวเขต 0.80 ม. ด้านถนน"), ("รายการ BOQ", "หมวด 14 งานภายนอก")],
                 "IfcDistributionChamberElement")
        if g is not None:
            out.append((g, "manhole"))
    return out


def ring_length(E, s) -> tuple:
    """(length of the drain ring, number of manholes) — the BOQ's numbers,
    the same as the 3D's."""
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    face = [(float(r["x"]) - half, float(r["y"]) - half, float(r["x"]) + float(r["w"]) + half,
             float(r["y"]) + float(r["d"]) + half) for r in rooms]
    d = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    ring = _outline(_close_notches([(a - d, b - d, c + d, e_ + d) for a, b, c, e_ in face]))
    holes = set()
    for a, b in ring:
        L = math.dist(a, b)
        n = max(1, math.ceil(L / 6.0 - 1e-9))
        for k in range(n + 1):
            holes.add((round(a[0] + (b[0] - a[0]) * k / n, 4), round(a[1] + (b[1] - a[1]) * k / n, 4)))
    return sum(math.dist(a, b) for a, b in ring), len(holes)


def outfall(E, s) -> dict | None:
    """ท่อระบายน้ำออกนอกอาคาร (owner's list item 28): from the drain ring's manhole nearest the road,
    a Ø 0.30 m pipe to the last manhole (บ่อพักสุดท้าย) 0.80 m inside the lot line, then on through
    the lot line into the public drain — no water leaves the lot without a last manhole to sample and
    clean (กฎกระทรวงฯ การระบายน้ำทิ้ง). {"start", "mh", "end", "len_in" (ring → last manhole),
    "len_out" (last manhole → public drain)} in the building's frame; the lot is the deed's when given
    (its road edge), else the drawn lot's front."""
    from core import wanic_fence as FE
    from core import wanic_site as SI
    data = E.get("_data")
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    if not rooms:
        return None
    face = [(float(r["x"]) - half, float(r["y"]) - half, float(r["x"]) + float(r["w"]) + half,
             float(r["y"]) + float(r["d"]) + half) for r in rooms]
    d = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    ring = _outline(_close_notches([(a - d, b - d, c + d, e_ + d) for a, b, c, e_ in face]))
    if not ring:
        return None
    holes = []
    for a, b in ring:
        L = math.dist(a, b)
        n = max(1, math.ceil(L / 6.0 - 1e-9))
        holes += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
    lot = SI.lot_of(data) if data is not None else None
    if lot:
        e = next(e for e in SI.checks(data, E)["edges"] if e["road"])
        ra, rb, out_n = e["a"], e["b"], e["out"]
    else:
        (x0, y0, x1, y1), _bx = FE.lot_of(data) if data is not None else ((0, -5, 10, 10), None)
        ra, rb, out_n = (x0, y0), (x1, y0), (0.0, -1.0)

    def foot(p):
        return SI._seg_dist(p, ra, rb)
    start = min(holes, key=lambda p: foot(p)[0])
    dist, f = foot(start)
    if dist < 1.2:
        return None
    mh = (f[0] - out_n[0] * 0.80, f[1] - out_n[1] * 0.80)
    end = (f[0] + out_n[0] * 0.50, f[1] + out_n[1] * 0.50)      # into the public drain
    return {"start": start, "mh": mh, "end": end, "lot_pt": f,
            "len_in": max(math.dist(start, mh) - 0.80, 0.0), "len_out": max(math.dist(mh, end) - 0.40, 0.0)}


def walk_area(E, s) -> float:
    lib = E["lib"]
    half = float(lib["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    w = max(float(s.get("walk_w", 1.0) or 0.0), 0.0)
    face = [(float(r["x"]) - half, float(r["y"]) - half, float(r["x"]) + float(r["w"]) + half,
             float(r["y"]) + float(r["d"]) + half) for r in rooms]
    grow = [(a - w, b - w, c + w, d + w) for a, b, c, d in face]
    return sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in _rect_union_cells(grow, face))


BATTER_OFF = 1.00              # ผังบริเวณ out of the building (m)
BATTER_POST = 2.00             # its posts' spacing (m)
FT3_PER_M_1H3 = 1.5 * 3 / 144 * 3.28084     # 1½"×3": ลบ.ฟ. a metre


def bill(data, E, add, labour) -> None:
    """Add หมวด 1, 11–15 lines to the BOQ through ``add(group, desc, qty,
    unit, mat_key=…, lab=…/lab_code=…, basis=…, ref=…, note=…)``."""
    from core import wanic_building as B
    s = E["settings"]
    if not s.get("mep", True) or not E["n"]:
        return
    rooms = plan(data, E)
    top = E["floors"][0]["rooms"]
    xs = [float(r["x"]) for r in top] + [float(r["x"]) + float(r["w"]) for r in top]
    ys = [float(r["y"]) for r in top] + [float(r["y"]) + float(r["d"]) for r in top]
    W, D = max(xs) - min(xs), max(ys) - min(ys)
    footprint = sum(float(r["w"]) * float(r["d"]) for r in top)
    perim = sum(math.dist(a, b) for a, b in B.outline_segments(top))
    unlisted = "ค่าแรงไม่มีในบัญชี ว480 — ราคาพร้อมติดตั้ง (หรือร้อยละ 30–37 ของค่าวัสดุ)"
    W480 = "ว480"

    def lab(code, spec="", note=""):
        from core import wanic_w480 as WL
        return WL.rate(code, spec, note)

    # --- 1 งานเตรียมพื้นที่ ------------------------------------------------
    g = "prep"
    site = (W + 4.0) * (D + 4.0)
    add(g, "ถางป่า ขุดตอ ปรับพื้นที่ก่อสร้าง", site, "ตร.ม.",
        mat_key="ค่าปรับพื้นที่ก่อสร้าง (เหมา/ตร.ม.)",
        basis=f"({W:.2f} + 4) × ({D:.2f} + 4) ม. (อาคาร + รอบละ 2 ม.)",
        ref="งานเตรียมพื้นที่", note=unlisted)
    # ผังบริเวณ by its length (review 28 Dec: «1 งาน 36 บาท» for any house): the batter boards 1.00 m out of
    # the building all round — the outline + 8 × 1.00 m at the corners; rails and posts ไม้ยาง 1½"×3",
    # posts @ 2.00 m and at each corner, 1.20 m long (0.50 m in the ground)
    L_bb = perim + 8 * BATTER_OFF
    posts = math.ceil(L_bb / BATTER_POST - 1e-9) + 4
    add(g, "วางผังอาคาร ทำผังบริเวณ (Batter Board) ห่างอาคาร 1.00 ม. โดยรอบ", L_bb, "ม.",
        mat_key="ค่าวางผังอาคาร (ต่อ ม.)", basis=f"เส้นรอบอาคาร {perim:.2f} + 8 × {BATTER_OFF:.2f} ม. (มุม)",
        ref="งานเตรียมพื้นที่", note=unlisted)
    add(g, 'ไม้ยาง 1½"×3" ทำผังบริเวณ (ไม้ผัง + หลักผัง)', (L_bb + posts * 1.20) * FT3_PER_M_1H3, "ลบ.ฟ.",
        mat_key='ไม้ยาง 1½"×3"', only="mat",
        basis=f"ไม้ผัง {L_bb:.2f} ม. + หลัก {posts} ต้น × 1.20 ม. (@ {BATTER_POST:.2f} ม. + มุม 4) × 0.1025 ลบ.ฟ./ม.",
        ref="งานเตรียมพื้นที่")

    # --- 11 สุขาภิบาล -------------------------------------------------------
    g = "plumbing"
    # owner 25 Dec «ถอดแบบถูกต้องทุกชิ้น»: only the fittings that use water are points — the furniture (bed,
    # wardrobe, desk …), mirrors, holders and grab bars are not (the model's own rule: SUPPLY/SOIL/GREY_TYPES)
    fx = [e for e in E["fixtures"]]
    types = [str(e["fx"].get("type", "")) for e in fx]
    wcs = sum(1 for t in types if t in SOIL_TYPES)
    wets = [r for r in rooms if r["kind"] == "wet"]
    kitchens = [r for r in rooms if r["kind"] == "kitchen"]
    sinks = sum(1 for t in types if t in ("SK1", "SK2"))
    n_fx = sum(1 for t in types if t in SUPPLY_TYPES)
    k_open = max(len(kitchens) - sinks, 0)              # a kitchen with no sink placed: its own point
    points = n_fx + k_open + 2                           # + ก๊อกสนาม 2 จุด
    from core import wanic_runs as RN
    run_len = RN.lengths(data)
    # the pipes the model laid (owner 25 Dec): used while the plan is the one the model was built from
    mm = (data or {}).get("model_measure") or {}
    if mm.get("sig") != B.geo_sig(data):
        mm = {}
    MM = "ตามท่อในโมเดล"

    def model_q(key, n_pts=0):
        """(metres, basis) of a pipe the model measured — × 1.05 for the joints, as a traced run."""
        L = float(mm.get(key) or 0.0)
        return L * 1.05, f"{MM} {L:.2f} ม. × 1.05 (ข้อต่อ เศษตัด)"
    if points:
        supply = points * 3.0 + perim / 2 + 10.0
        sup_basis = f"{points} จุด × 3 ม. + ท่อเมนรอบอาคาร {perim / 2:.1f} ม. + จากมาตรวัด 10 ม."
        if mm.get("supply") and "supply" not in run_len:
            supply, sup_basis = model_q("supply")
        if "supply" in run_len:                         # traced on the SN sheets: measured
            supply = run_len["supply"] * 1.05 + points * RN.RUN_TYPES["supply"][3]
            sup_basis = (f"วัดแนวท่อตามแบบ {run_len['supply']:.2f} ม. × 1.05 + ท่อขึ้นจุดใช้น้ำ {points} × "
                         f"{RN.RUN_TYPES['supply'][3]:g} ม.")
        add(g, "ท่อประปา PVC ชั้น 13.5 ขนาด Ø ½\" พร้อมข้อต่อ", supply, "ม.",
            mat_key="ท่อ PVC ประปา ½\" ชั้น 13.5 (รวมข้อต่อ)", lab=lab("3.8", "1/2"),
            basis=sup_basis, ref=f"มยผ. 1201 · {W480} 3.8")
        add(g, "ประตูน้ำ/สต๊อปวาล์ว Ø ½\"", points, "ชุด", mat_key="สต๊อปวาล์ว ½\"",
            lab=lab("3.11", "STOP VALVE"), basis="1 ชุดต่อจุดใช้น้ำ", ref=f"{W480} 3.11")
        add(g, "ก๊อกสนาม Ø ½\"", 2, "ชุด", mat_key="ก๊อกสนาม ½\"",
            lab=lab("3.11", "ก็อกสนาม"), basis="รอบอาคาร 2 จุด", ref=f"{W480} 3.11")
        add(g, "มาตรวัดน้ำ Ø ½\" พร้อมประตูน้ำ", 1, "ชุด", mat_key="มาตรวัดน้ำ ½\"",
            lab=lab("3.12", "Dia 1/2"), basis="1 ชุดต่ออาคาร", ref=f"{W480} 3.12")
    drains = sum(1 for t in types if t in GREY_TYPES and t != "FD") + k_open
    def measured(kind, n_pts, auto_q, auto_basis):
        key = {"drain": "grey", "soil": "soil", "vent": "vent"}.get(kind)
        if kind not in run_len and key and mm.get(key):
            return model_q(key)
        if kind not in run_len:
            return auto_q, auto_basis
        drop = RN.RUN_TYPES[kind][3]
        return (run_len[kind] * 1.05 + n_pts * drop,
                f"วัดแนวท่อตามแบบ {run_len[kind]:.2f} ม. × 1.05" + (f" + ท่อลงจุด {n_pts} × {drop:g} ม." if drop else ""))
    if drains > 0 or "drain" in run_len:
        q_, b_ = measured("drain", drains, drains * 3.0 + 6.0, f"{drains} จุด × 3 ม. + 6 ม. ถึงบ่อพัก")
        add(g, "ท่อน้ำทิ้ง PVC ชั้น 8.5 ขนาด Ø 2\" พร้อมข้อต่อ", q_, "ม.",
            mat_key="ท่อ PVC 2\" ชั้น 8.5 (รวมข้อต่อ)", lab=lab("3.7", "Dia 2\""),
            basis=b_, ref=f"{W480} 3.7")
    if mm.get("treated"):                               # ถังบำบัด → ท่อระบายน้ำรอบอาคาร: in the model, so in the bill
        q_, b_ = model_q("treated")
        add(g, "ท่อน้ำที่ผ่านการบำบัด PVC ชั้น 8.5 ขนาด Ø 4\" (ถังบำบัด → ท่อระบายน้ำ) พร้อมข้อต่อ", q_, "ม.",
            mat_key="ท่อ PVC 4\" ชั้น 8.5 (รวมข้อต่อ)", lab=lab("3.7", "Dia 4\""),
            basis=b_, ref=f"{W480} 3.7")
    if wcs or "soil" in run_len:
        q_, b_ = measured("soil", wcs, wcs * 3.0 + 4.0, f"{wcs} โถ × 3 ม. + 4 ม. ถึงถังบำบัด")
        add(g, "ท่อโสโครก PVC ชั้น 8.5 ขนาด Ø 4\" พร้อมข้อต่อ", q_, "ม.",
            mat_key="ท่อ PVC 4\" ชั้น 8.5 (รวมข้อต่อ)", lab=lab("3.7", "Dia 4\""),
            basis=b_, ref=f"{W480} 3.7")
        q_, b_ = measured("vent", 0, wcs * 4.0, f"{wcs} โถ × 4 ม.")
        # Ø 2": not smaller than half the soil pipe (มาตรฐานงานสุขาภิบาล ข้อ 4.1, the drawings' note 11)
        add(g, "ท่ออากาศ PVC Ø 2\" (ท่อโสโครก → ออกผนังใต้ชายคา) พร้อมข้อต่อและหัวกันแมลง", q_, "ม.",
            mat_key="ท่อ PVC 2\" ชั้น 8.5 (รวมข้อต่อ)", lab=lab("3.7", "Dia 2\""),
            basis=b_, ref=f"มยผ. 1201 · {W480} 3.7")
    if wets:
        add(g, "ตะแกรงกันกลิ่น ฟลอร์เดรน (FD) Ø 2\"", len(wets), "ชุด",
            mat_key="ฟลอร์เดรนกันกลิ่น 2\"", lab=lab("3.13", "Dia 2\""),
            basis="1 ชุดต่อห้องน้ำ", ref=f"{W480} 3.13")
    beds = sum(1 for r in rooms if r["kind"] == "bed")
    from core import wanic_sanitary as SAN
    san = SAN.design(data)
    if wcs or beds:
        st_ = san["septic"]
        size, persons = st_["litres"], san["users"]
        add(g, f"ถังบำบัดน้ำเสียสำเร็จรูป {size:,} ลิตร (ผู้อยู่อาศัย {persons} คน)", st_["count"],
            "ชุด", mat_key=f"ถังบำบัดน้ำเสียสำเร็จรูป {size:,} ลิตร (พร้อมติดตั้ง)",
            basis=san["users_from"], ref="กฎกระทรวง/มยผ. ระบบบำบัดน้ำเสีย",
            note=unlisted)
        add(g, "บ่อพักตะแกรง ค.ส.ล. ภายใน 0.40×0.40 ลึก 0.60 ม. พร้อมตะแกรงสแตนเลสและฝา (SP)", 1, "บ่อ",
            mat_key="บ่อพักตะแกรง ค.ส.ล. 0.40×0.40 ม. พร้อมตะแกรงและฝา",
            basis="บนท่อน้ำที่ผ่านการบำบัด ก่อนลงท่อระบายน้ำ 1 บ่อ (ตามโมเดล)", ref="มยผ. 1201", note=unlisted)
        add(g, "ท่ออากาศถังบำบัด PVC Ø 2\" สูงจากดิน 1.80 ม. ปลายสามทางคว่ำ (หมวกกันฝน) บุตะแกรง",
            st_["count"] * TANK_VENT_L, "ม.", mat_key="ท่อ PVC 2\" ชั้น 8.5 (รวมข้อต่อ)", lab=lab("3.7", "Dia 2\""),
            basis=f"{st_['count']} ถัง × {TANK_VENT_L:.2f} ม. (จากโดมถังถึงหมวกกันฝน ตามโมเดล)",
            ref=f"{W480} 3.7")
        add(g, "บ่อตรวจท่อโสโครก ค.ส.ล. 0.40×0.40 ม. พร้อมฝาปิด (MH-01)", 1, "บ่อ",
            mat_key="บ่อตรวจ ค.ส.ล. 0.40×0.40 ม. พร้อมฝา", basis="ก่อนเข้าถังบำบัด 1 บ่อ",
            ref="มยผ. 1201", note=unlisted)
    if kitchens:
        add(g, f"บ่อดักไขมันสำเร็จรูป {san['grease']['litres']} ลิตร", len(kitchens), "ชุด",
            mat_key=f"บ่อดักไขมันสำเร็จรูป {san['grease']['litres']} ลิตร (พร้อมติดตั้ง)",
            basis=f"1 ชุดต่อครัว · ผู้ใช้ {san['users']} คน",
            ref="มยผ. 1201", note=unlisted)

    # --- 12 ไฟฟ้า -----------------------------------------------------------
    g = "electric"
    lights = sum(r["lights"] for r in rooms)
    outlets = sum(r["outlets"] for r in rooms)
    switches = sum(r["switches"] for r in rooms)
    tvs = sum(r["tv"] for r in rooms)
    fans = sum(r["fan"] for r in rooms)
    acs = [r for r in rooms if r["ac"]]
    heaters = sum(1 for r in rooms if r["heater"])
    add(g, "ดวงโคมดาวน์ไลท์ LED 1×18 วัตต์ พร้อมหลอด", lights, "ชุด",
        mat_key="ดวงโคม LED ดาวน์ไลท์ 18 W", lab=lab("4.58", "1 - 18"),
        basis="1 ชุดต่อพื้นที่ ≤ 9 ตร.ม. (ห้องน้ำ/ทางเดิน 1 ชุด)",
        ref=f"วสท. แสงสว่างภายในอาคาร · {W480} 4.58")
    outdoor = len(wall_lamp_points(E))
    if outdoor:
        add(g, "โคมไฟติดผนังภายนอก LED 10 วัตต์ กันน้ำ IP65", outdoor, "ชุด",
            mat_key="โคมไฟติดผนังภายนอก LED 10 W IP65", lab=lab("4.58", "1 - 18"),
            basis="ผิวนอกเสารอบอาคาร สูง 2.20 ม.", ref=f"วสท. 2001 · {W480} 4.58")
    add(g, "สวิตช์ทางเดียว 1 ช่อง พร้อมฝาครอบ", switches, "ชุด",
        mat_key="สวิตช์ทางเดียว 1 ช่อง", lab=lab("4.53", "Single Switch 1"),
        basis="ข้างประตูทุกบาน สูง 1.20 ม.", ref=f"{W480} 4.53")
    add(g, "เต้ารับคู่ 3 ขา มีสายดิน", outlets, "ชุด",
        mat_key="เต้ารับคู่ 3 ขา มีกราวด์", lab=lab("4.53", "Duplex Receptacle 2P + G"),
        basis="ตามชนิดห้อง สูง 0.30 ม. (ห้องน้ำ/ครัว 1.20 ม.)",
        ref=f"วสท. 2001 · {W480} 4.53")
    if tvs:
        add(g, "เต้ารับโทรทัศน์ (TV Outlet)", tvs, "ชุด", mat_key="เต้ารับโทรทัศน์",
            lab=lab("4.53", "T.V. Outlet"), basis="ห้องนอน/ห้องนั่งเล่น", ref=f"{W480} 4.53")
    # ระบบสื่อสาร (ตารางถอดแบบของ อ.โสภณ «งานระบบสื่อสาร»): TV, LAN and telephone — a TV and a LAN
    # outlet in every room that has a TV point (bedrooms, living), one telephone outlet in the living room;
    # each its own cable home-run to the panel's corner, measured on the model: along the floor (x + y), up
    # one storey height a floor, and 2 × 2.40 m down/up the wall to the outlet and at the panel
    comm = comm_points(E, rooms)
    if comm:
        runs = {"tv": 0.0, "lan": 0.0, "tel": 0.0}
        n_ = {"tv": 0, "lan": 0, "tel": 0}
        for kind_, length_ in comm:
            runs[kind_] += length_
            n_[kind_] += 1
        if n_["lan"]:
            add(g, "เต้ารับคอมพิวเตอร์ (LAN Outlet RJ45 CAT6)", n_["lan"], "ชุด", mat_key="เต้ารับ LAN RJ45 CAT6",
                lab=lab("4.53", "Computer Outlet"), basis="1 จุดคู่กับเต้ารับโทรทัศน์ทุกจุด (ห้องนอน/ห้องนั่งเล่น)",
                ref=f"ระบบสื่อสาร · {W480} 4.53")
        if n_["tel"]:
            add(g, "เต้ารับโทรศัพท์ (Telephone Outlet RJ11)", n_["tel"], "ชุด", mat_key="เต้ารับโทรศัพท์ RJ11",
                lab=lab("4.53", "Telephone Outlet"), basis="1 จุดที่ห้องนั่งเล่น", ref=f"ระบบสื่อสาร · {W480} 4.53")
        how_ = "วัดในโมเดล: ตามพื้นจากตู้ไฟ (x + y) + ความสูงชั้น + ขึ้น/ลงผนัง 2 × 2.40 ม."
        if runs["tv"]:
            add(g, "สายนำสัญญาณโทรทัศน์ RG6 (ระบบสื่อสาร)", runs["tv"], "ม.", waste=5.0, mat_key="สาย RG6",
                basis=f"{n_['tv']} จุด เดินตรงถึงตู้ · " + how_, ref="ระบบสื่อสาร (ไม่มีในบัญชี ว480 — ค่าแรงกรอกเอง)")
        if runs["lan"]:
            add(g, "สาย UTP CAT6 (ระบบสื่อสาร)", runs["lan"], "ม.", waste=5.0, mat_key="สาย UTP CAT6",
                basis=f"{n_['lan']} จุด เดินตรงถึงตู้ · " + how_, ref="ระบบสื่อสาร (ไม่มีในบัญชี ว480 — ค่าแรงกรอกเอง)")
        if runs["tel"]:
            add(g, "สายโทรศัพท์ Ap-Fig 8 (0.50 มม.) 4 คู่ (ระบบสื่อสาร)", runs["tel"], "ม.", waste=5.0,
                mat_key="สายโทรศัพท์ Ap-Fig 8 0.50 มม. 4 คู่", lab=lab("4.27", "4 Pairs"),
                basis=f"{n_['tel']} จุด · " + how_, ref=f"ระบบสื่อสาร · {W480} 4.27")
        add(g, "ท่อร้อยสาย EMT ½\" ระบบสื่อสาร (แยกจากท่อไฟฟ้า)", sum(runs.values()), "ม.", waste=5.0,
            mat_key="ท่อ EMT 1/2 นิ้ว", lab=lab("4.44", "20 mm"),
            basis="ยาวเท่าแนวสายสื่อสาร (1 ท่อต่อ 1 จุด)", ref=f"ระบบสื่อสาร · {W480} 4.44")
    c_light = max(1, math.ceil(lights / 10))
    c_out = max(1, math.ceil(outlets / 8))
    circuits = c_light + c_out + len(acs) + heaters
    # สายไฟและท่อ วัดจากแนวท่อเดินลอยในโมเดล 3 มิติ (core/wanic_wiring) — L N G ทุกวงจร
    from core import wanic_wiring as WR
    lay = WR.layout(data, E)
    slack = 0.5                                       # ม. ต่อปลายสายที่จุดต่อ
    wire = 3 * (lay["light_m"] + slack * (lights + switches))
    add(g, "สาย IEC 01 (THW) 1.5 ตร.มม. (วงจรแสงสว่าง L N G)", wire, "ม.",
        mat_key="สาย THW 1.5 ตร.มม.", lab=lab("4.22", "1.5 sq"),
        basis=f"ท่อวงจรแสงสว่างในโมเดล {lay['light_m']:.1f} ม. × 3 เส้น + เผื่อต่อสาย {slack} ม./จุด",
        ref=f"วสท. 2001 · {W480} 4.22")
    wire2 = 3 * (lay["power_m"] + slack * outlets)
    add(g, "สาย IEC 01 (THW) 2.5 ตร.มม. (วงจรเต้ารับ L N G)", wire2, "ม.",
        mat_key="สาย THW 2.5 ตร.มม.", lab=lab("4.24"),
        basis=f"ท่อวงจรเต้ารับในโมเดล {lay['power_m']:.1f} ม. × 3 เส้น + เผื่อต่อสาย {slack} ม./จุด",
        ref=f"วสท. 2001 · {W480} 4.24")
    dedicated = (len(acs) + heaters) * 15.0
    by_size: dict = {}                                # วงจรเฉพาะ: each AC / heater on its own wire size
    for r in rooms:
        for size, what in ((r.get("ac_wire") if r["ac"] else 0, "แอร์"),
                           (r.get("heater_wire") if r["heater"] else 0, "น้ำอุ่น")):
            if size:
                n_, names = by_size.get(size, (0, []))
                by_size[size] = (n_ + 1, names + [f"{what} {r['room'].get('name') or ''}".strip()])
    for size, (cnt, names) in sorted(by_size.items()):
        sz = f"{size:g}"
        add(g, f"สาย THW {sz} ตร.มม. + สายดิน (วงจรเฉพาะ แอร์/เครื่องทำน้ำอุ่น)", cnt * 15.0 * 3,
            "ม.", mat_key=f"สาย THW {sz} ตร.มม.", lab=lab("4.22", f"{sz} sq"),
            basis=f"{cnt} วงจร × 15 ม. × 3 เส้น (L N G): " + ", ".join(names[:6]),
            ref=f"วสท. 2001 วงจรเฉพาะ · {W480} 4.22")
    from core import wanic_runs as RN
    rl = RN.lengths(data)
    if "conduit" in rl:                                  # traced on the EE sheets: measured, a drop to each point
        n_dev = lights + switches + outlets
        add(g, WR.CONDUIT, rl["conduit"] * 1.05 + n_dev * RN.RUN_TYPES["conduit"][3] + dedicated, "ม.",
            mat_key="ท่อ EMT 1/2 นิ้ว", lab=lab("4.44", "20 mm"),
            basis=f"วัดแนวท่อตามแบบไฟฟ้า {rl['conduit']:.2f} ม. × 1.05 + ท่อลงจุด {n_dev} × "
                  f"{RN.RUN_TYPES['conduit'][3]:g} ม. + วงจรเฉพาะ {dedicated:.0f} ม.", ref=f"วสท. 2001 · {W480} 4.44")
    else:
        add(g, WR.CONDUIT, lay["length"] * 1.05 + dedicated, "ม.",
            mat_key="ท่อ EMT 1/2 นิ้ว", lab=lab("4.44", "20 mm"),
            basis=f"วัดแนวท่อในโมเดล {lay['length']:.1f} ม. × 1.05 (ต่อท่อ/ตัดเศษ) + วงจรเฉพาะ {dedicated:.0f} ม. "
                  "— เดินลอยบนผิวผนัง/ฝ้า ไม่สกัดผนัง", ref=f"วสท. 2001 · {W480} 4.44")
    add(g, "กิ๊บจับท่อ EMT ½\" (Saddle) พร้อมพุกและสกรู", lay["clips"], "ตัว",
        mat_key="กิ๊บจับท่อ EMT 1/2 นิ้ว", basis="ทุก 1.00 ม. และสองข้างของทุกจุดเลี้ยว",
        ref="วสท. 2001 การยึดท่อ", note=unlisted)
    add(g, "กล่องพักสาย 4\"×4\" (Junction Box) เดินลอย", len(lay["jboxes"]), "ใบ",
        mat_key="กล่องพักสาย 4x4 นิ้ว", basis="1 ใบ ต่อจุดแยกลงสวิตช์/เต้ารับ และจุดแยกไปดวงโคม บนท่อรอบห้อง",
        ref="วสท. 2001", note=unlisted)
    if lay.get("lampboxes"):                         # จุดต่อดวงโคม (owner 10 Dec «งานระบบไฟฟ้า และจุดต่อ»)
        add(g, "กล่องแปดเหลี่ยม 4\" (Octagon Box) ติดฝ้า สำหรับจุดต่อดวงโคม", len(lay["lampboxes"]), "ใบ",
            mat_key="กล่องแปดเหลี่ยม 4 นิ้ว", basis="1 ใบ ต่อดวงโคมทุกดวง (จุดต่อสายเข้าดวงโคม)",
            ref="วสท. 2001", note=unlisted)
    if lay.get("flex_m"):
        add(g, "ท่ออ่อนร้อยสายไฟ (Flexible Conduit) ½\" พร้อมข้อต่อ", lay["flex_m"] * 1.10, "ม.",
            mat_key="ท่ออ่อนเหล็ก 1/2 นิ้ว", basis=f"จากกล่องแปดเหลี่ยมถึงดวงโคม {len(lay['flex'])} จุด × "
                                                 f"{lay['flex_m'] / max(len(lay['flex']), 1):.2f} ม. × 1.10",
            ref="วสท. 2001", note=unlisted)
    if lay.get("wireway_m"):
        add(g, "รางเดินสาย (Wireway) 50×100 มม. พร้อมฝาปิด", lay["wireway_m"], "ม.",
            mat_key="รางเดินสาย 50x100 มม.", basis="เหนือตู้คอนซูมเมอร์ถึงฝ้า (สายวงจรย่อยทุกวงจร)",
            ref="วสท. 2001", note=unlisted)
    n_ends = 2 * len(lay["jboxes"]) + len(lay.get("lampboxes") or []) + switches + outlets
    add(g, "คอนเนคเตอร์ท่อ EMT ½\" (Connector) เข้ากล่อง", n_ends, "ตัว",
        mat_key="คอนเนคเตอร์ EMT 1/2 นิ้ว", basis="ทุกปลายท่อที่เข้ากล่องพักสาย/กล่องแปดเหลี่ยม/บ็อกลอย",
        ref="วสท. 2001", note=unlisted)
    add(g, "บ็อกลอย 2\"×4\" สำหรับสวิตช์/เต้ารับติดลอย", switches + outlets, "ใบ",
        mat_key="บ็อกลอย 2x4 นิ้ว", basis="สวิตช์ + เต้ารับทุกจุด (ติดลอย ไม่ฝังผนัง)",
        ref="วสท. 2001", note=unlisted)
    add(g, f"ตู้ควบคุมไฟฟ้า (Consumer Unit) {circuits + 2} ช่อง พร้อมเมนเบรกเกอร์ "
           "และกันดูด (RCBO)", 1, "ชุด", mat_key="ตู้คอนซูมเมอร์ยูนิต (พร้อมเมน+RCBO)",
        lab=lab("4.57"), basis=f"วงจรแสงสว่าง {c_light} เต้ารับ {c_out} แอร์ {len(acs)} "
                                f"น้ำอุ่น {heaters} + สำรอง 2", ref=f"วสท. 2001 · {W480} 4.57")
    add(g, "เบรกเกอร์ย่อย 1P (16/20/32 A)", circuits, "ชุด",
        mat_key="เบรกเกอร์ลูกย่อย 1P", lab=lab("4.57"), basis="1 ตัวต่อวงจร",
        ref=f"{W480} 4.57")
    add(g, "หลักดิน (Ground Rod) Ø 5/8\" ยาว 2.40 ม. พร้อมสายต่อหลักดิน", 1, "ชุด",
        mat_key="หลักดิน 5/8\" × 2.40 ม. พร้อมสาย", basis="1 ชุดต่ออาคาร",
        ref="วสท. 2001 การต่อลงดิน", note=unlisted)

    # --- 13 ปรับอากาศ -------------------------------------------------------
    g = "hvac"
    sizes: dict = {}
    for r in acs:
        sizes[r["ac"]] = sizes.get(r["ac"], 0) + 1
    for btu, cnt in sorted(sizes.items()):
        add(g, f"เครื่องปรับอากาศแยกส่วนติดผนัง {btu:,} BTU/ชม. (Inverter) พร้อมแผ่นยึดคอยล์เย็น", cnt, "ชุด",
            mat_key=f"เครื่องปรับอากาศติดผนัง {btu:,} BTU", lab=lab("5.1", f"{btu:,}"),
            basis="ห้องนอน 800 / นั่งเล่น 900 BTU ต่อ ตร.ม. · คอยล์เย็น + คอยล์ร้อน + แผ่นยึดคอยล์เย็น "
                  "(มากับเครื่อง ยึดผนังด้วยพุกและสกรู) ชุดละ 1",
            ref=f"{W480} 5.1 (ค่าติดตั้งเครื่อง)")
    if acs:
        n = len(acs)
        add(g, "ท่อทองแดง Type L Ø 3/8\" + Ø 1/2\" (ท่อน้ำยา)", n * 4.0 * 2, "ม.",
            mat_key="ท่อทองแดง Type L 3/8\"+1/2\"", lab=lab("5.4", "3/8"),
            basis=f"{n} ชุด × 4 ม. × 2 เส้น", ref=f"{W480} 5.4")
        add(g, "ฉนวนหุ้มท่อน้ำยา หนา 3/4\"", n * 4.0 * 2, "ม.",
            mat_key="ฉนวนหุ้มท่อ 3/4\"", lab=lab("5.6", "1/2\" Thick 3/4"),
            basis=f"{n} ชุด × 4 ม. × 2 เส้น", ref=f"{W480} 5.6")
        add(g, "ท่อน้ำทิ้งแอร์ PVC Ø 3/4\"", n * 4.0, "ม.",
            mat_key="ท่อ PVC 3/4\" ชั้น 8.5", lab=lab("5.5", "3/4"),
            basis=f"{n} ชุด × 4 ม.", ref=f"{W480} 5.5")
        add(g, "ขาแขวนคอยล์ร้อน เหล็กฉากชุบสังกะสี ยึดผนังด้วยพุกเหล็ก", n, "ชุด",
            mat_key="แท่นคอยล์ร้อน (พร้อมติดตั้ง)", basis="1 ชุดต่อเครื่อง",
            ref="งานปรับอากาศ", note=unlisted)
    if fans:
        add(g, "พัดลมระบายอากาศ ติดผนัง/ฝ้า 8\"", fans, "ชุด",
            mat_key="พัดลมระบายอากาศ 8\"", lab=lab("5.2"),
            basis="ห้องน้ำ ห้องครัว ห้องละ 1 ชุด", ref=f"{W480} 5.2")

    # --- 14 ภายนอก ----------------------------------------------------------
    g = "external"
    ring, pits = ring_length(E, s)
    d_off = max(float(s.get("drain_off", 1.5) or 0.0), 0.4)
    add(g, "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. รอบอาคาร", max(ring - pits * 0.60, 0.0), "ม.",
        mat_key="ท่อ คสล. Ø 0.30 ม. (มอก.)",
        basis=f"แนวท่อห่างผิวนอกเสา {d_off:.2f} ม. ยาว {ring:.1f} ม. หักบ่อพัก",
        ref="งานระบายน้ำภายนอก", note=unlisted)
    add(g, "บ่อพัก ค.ส.ล. ขนาด 0.60×0.60 ม. พร้อมฝาตะแกรง", pits, "บ่อ",
        mat_key="บ่อพัก คสล. 0.60×0.60 ม. (พร้อมฝา)", basis="ทุกมุม และทุกระยะไม่เกิน 6 ม.",
        ref="งานระบายน้ำภายนอก", note=unlisted)
    of = outfall(E, s)
    if of:
        add(g, "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. ออกนอกที่ดิน (บ่อพักรอบอาคาร → บ่อพักสุดท้าย → ท่อสาธารณะ)",
            of["len_in"] + of["len_out"], "ม.", mat_key="ท่อ คสล. Ø 0.30 ม. (มอก.)",
            basis=f"{of['len_in']:.2f} + {of['len_out']:.2f} ม. ลาด 1:200", ref="งานระบายน้ำภายนอก", note=unlisted)
        add(g, "บ่อพักสุดท้าย ค.ส.ล. 0.60×0.60 ม. ก่อนลงท่อสาธารณะ", 1, "บ่อ",
            mat_key="บ่อพัก คสล. 0.60×0.60 ม. (พร้อมฝา)", basis="ในเขตที่ดิน ห่างแนวเขต 0.80 ม.",
            ref="งานระบายน้ำภายนอก", note=unlisted)
        add(g, "เจาะ/เชื่อมต่อท่อระบายน้ำสาธารณะ (ขออนุญาตท้องถิ่น)", 1, "จุด",
            mat_key="ค่าเชื่อมต่อท่อสาธารณะ", basis="1 จุด", ref="งานระบายน้ำภายนอก", note=unlisted)
    walk_w = max(float(s.get("walk_w", 1.0) or 0.0), 0.0)
    if walk_w > 0.05:
        wa = walk_area(E, s)
        add(g, f"ทางเท้ารอบอาคาร ค.ส.ล. กว้าง {walk_w:.2f} ม. หนา 0.10 ม.", wa * 0.10, "ลบ.ม.",
            mat_key="คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)",
            lab=lab("1.7", "", "ทางเท้า"), basis=f"พื้นที่ {wa:.2f} ตร.ม. × 0.10 ม.",
            ref=f"{W480} 1.7 (ทางเท้า ทางระบายน้ำ)")
        add(g, "ทรายรองใต้ทางเท้า หนา 0.05 ม. (บดอัดด้วยแรงคน)", wa * 0.05, "ลบ.ม.",
            waste=25.0, mat_key="ทรายหยาบ", lab=lab("1.4"),
            basis=f"พื้นที่ {wa:.2f} ตร.ม. × 0.05 ม.",
            ref=f"หลักเกณฑ์ 4.1 ข้อ 2.1 (เผื่อ 25%) · {W480} 1.4")

    # --- 15 อื่นๆ ------------------------------------------------------------
    g = "misc"
    add(g, "ป้ายประชาสัมพันธ์โครงการ", 1, "ป้าย", mat_key="ป้ายโครงการ (พร้อมติดตั้ง)",
        basis="1 ป้ายต่อโครงการ", ref="งานอื่นๆ", note=unlisted)
    add(g, "ทำความสะอาดอาคารและพื้นที่ก่อนส่งมอบ", footprint * E["n"], "ตร.ม.",
        mat_key="ค่าทำความสะอาด (ต่อ ตร.ม.)", basis="พื้นที่ใช้สอยทุกชั้น",
        ref="งานอื่นๆ", note=unlisted)
