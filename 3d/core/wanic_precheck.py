# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ตรวจความครบถ้วนก่อนคำนวณโครงสร้าง (owner, 3 Dec «เมื่อกดปุ่มนี้ ให้ตรวจสอบก่อนว่ามีโมเดลได้สร้างจริงหรือไม่
และครบตามหลักวิศวกรรมอาคารหรือไม่ มีการสร้างคานยื่น พื้นยื่น จำนวนกี่ชุด … หากข้อมูลครบ ให้แจ้งว่าข้อมูลครบ
พร้อมคำนวณโครงสร้าง หากไม่ครบ ให้แจ้งว่ายังขาดอะไร และให้โปรแกรมเติมให้ครบ»).

The load path of a building, from the ground up: every column on a stump on a footing (on piles when
the job is on piles), ground beams, the beams of every floor, the roof beams, a slab in every room, a
stair between storeys, a roof — and the cantilevers (beams and slabs) counted, as they are calculated
with the rest. :func:`check` says what there is and what is missing; :func:`fill` makes what can be made.
Nothing here needs Qt.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    count: int
    ok: bool
    note: str = ""


@dataclass
class Report:
    items: list = field(default_factory=list)
    missing: list = field(default_factory=list)       # Thai, what is missing
    cant_beams: int = 0
    cant_slabs: int = 0
    floors: int = 0
    built: bool = True
    law: list = field(default_factory=list)            # ขนาดห้องที่ไม่ถึงเกณฑ์กฎกระทรวง (a warning)

    @property
    def ok(self) -> bool:
        return not self.missing

    def text(self) -> str:
        lines = [f"{'✔' if it.ok else '✘'} {it.name}: {it.count:,}" + (f" — {it.note}" if it.note else "")
                 for it in self.items]
        return "\n".join(lines)


def _covered(rm, below) -> bool:
    """The room stands over the rooms of the floor below (sampled on a 0.25 m grid, 5 cm in from its edges)."""
    x0, y0 = float(rm["x"]), float(rm["y"])
    w, d = float(rm["w"]), float(rm["d"])
    nx, ny = max(2, int(w / 0.25) + 1), max(2, int(d / 0.25) + 1)
    for i in range(nx):
        for j in range(ny):
            x = x0 + 0.05 + (w - 0.10) * i / (nx - 1)
            y = y0 + 0.05 + (d - 0.10) * j / (ny - 1)
            if not any(float(q["x"]) - 1e-6 <= x <= float(q["x"]) + float(q["w"]) + 1e-6 and
                       float(q["y"]) - 1e-6 <= y <= float(q["y"]) + float(q["d"]) + 1e-6 for q in below):
                return False
    return True


def cantilever_slabs(E) -> list:
    """พื้นยื่น: the slabs of an upper floor that reach past the floor below (a balcony, an overhang) —
    [(floor, room name)]."""
    floors = E.get("floors") or []
    out = []
    for k in range(1, len(floors)):
        below = floors[k - 1].get("rooms") or []
        for rm in floors[k].get("rooms") or []:
            if below and not _covered(rm, below):
                out.append((k, str(rm.get("name") or "ห้อง")))
    return out


def check(data, built: bool = True) -> Report:
    """What the structure has, floor by floor, and what it lacks. ``built``: the 3D model exists."""
    from core import wanic_building as B
    from core import wanic_free as FR
    rep = Report(built=built)
    E = B.elements(data)
    n = int(E.get("n") or 0)
    rep.floors = n
    lib = E.get("lib") or {}

    def item(name, count, need=True, note=""):
        ok = (count > 0) if need else True
        rep.items.append(Item(name, count, ok, note))
        if not ok:
            rep.missing.append(name)
    rooms = sum(len(f.get("rooms") or []) for f in E.get("floors") or [])
    item("แปลนพื้น (ห้อง)", rooms, note=f"{n} ชั้น" if n else "ยังไม่มีผัง — วาดห้องหรือนำเข้าแบบแปลนก่อน")
    if not rooms:
        return rep
    if not built:
        rep.items.append(Item("โมเดล 3 มิติ", 0, False, "ยังไม่ได้สร้างโมเดล"))
        rep.missing.append("โมเดล 3 มิติ")
    pile = B.foundation_mode(data) == "pile"
    nf = len(E["footings"])
    item("ฐานราก" + (" บนเสาเข็ม" if pile else " (ฐานแผ่)"), nf)
    if pile:
        piles = 0
        for f in E["footings"]:
            try:
                piles += int(float((lib.get(f["mark"]) or {}).get("piles") or 0))
            except (TypeError, ValueError):
                pass
        item("เสาเข็ม", piles, note="จำนวนตามฐานรากแต่ละแบบ")
    item("ตอม่อ", len(E["stumps"]))
    cols0 = [c for c in E["columns"] if c["floor"] == 0]
    feet = {(round(f["x"], 3), round(f["y"], 3)) for f in E["footings"]}
    for f in E["footings"]:
        feet |= {tuple(p) for p in f.get("nodes") or []}
    lone = [c for c in cols0 if (round(c["x"], 3), round(c["y"], 3)) not in feet]
    beams = [b for b in E["beams"] if not b.get("cant")]
    item("คานคอดิน", sum(1 for b in beams if b["level"] == 0))
    for k in range(n):
        item(f"เสา ชั้น {k + 1}", sum(1 for c in E["columns"] if c["floor"] == k),
             note=(f"{len(lone)} ต้นไม่มีฐานราก" if k == 0 and lone else ""))
        if lone and k == 0:
            rep.items[-1].ok = False
            rep.missing.append(f"ฐานรากใต้เสา {len(lone)} ต้น")
        if k + 1 < n:
            item(f"คาน ชั้น {k + 2}", sum(1 for b in beams if b["level"] == k + 1))
    item("คานรับหลังคา", sum(1 for b in beams if b.get("roof")))
    item("พื้น ค.ส.ล.", len(E["slabs"]), note="ทุกห้องทุกชั้น" if len(E["slabs"]) >= rooms else
         f"มี {len(E['slabs'])} จาก {rooms} ห้อง")
    roof = str(E["settings"].get("roof") or "")
    item("หลังคา", 1 if roof in B.ROOF_TYPES else 0, note=B.ROOF_TYPES.get(roof, "ยังไม่ได้เลือกทรงหลังคา"))
    if n > 1:
        storeys = {e["floor"] for e in E["stairs"]}
        item("บันได", len(E["stairs"]), note=f"{n - 1} ช่วงชั้น")
        if E["stairs"] and len(storeys) < n - 1:
            rep.items[-1].ok = False
            rep.missing.append("บันไดบางช่วงชั้น")
    unknown = sorted({e["mark"] for key in ("footings", "stumps", "columns", "beams", "slabs")
                      for e in E[key] if e.get("mark") not in lib})
    if unknown:
        rep.items.append(Item("รายการหน้าตัด (ไลบรารี)", len(unknown), False, "ไม่มีข้อมูล: " + ", ".join(unknown[:6])))
        rep.missing.append("หน้าตัด " + ", ".join(unknown[:6]))
    # ขนาดห้องตามกฎหมายควบคุมอาคาร (owner 16 Dec): a warning, the owner's plan is his to change
    from core import wanic_house_gallery as G
    law = G.room_law(data)
    rep.law = law
    rep.items.append(Item("ขนาดห้องตามกฎกระทรวง (ฉบับที่ 55 ข้อ 3, 4, 20–22)", rooms, not law,
                          "ทุกห้องผ่านขนาดขั้นต่ำ" if not law else
                          f"{len(law)} รายการไม่ถึงเกณฑ์: " + "; ".join(law[:3]) + (" …" if len(law) > 3 else "")))
    # คานยื่น พื้นยื่น: counted, and calculated with the rest
    free_c = [b for b in FR.free_of(data)["beams"] if b.get("cant")]
    rep.cant_beams = sum(1 for b in E["beams"] if b.get("cant")) + len(free_c)
    cs = cantilever_slabs(E)
    rep.cant_slabs = len(cs)
    rep.items.append(Item("คานยื่น", rep.cant_beams, True, "คำนวณเป็นคานยื่น (ปลายอิสระ) ลึก ≥ L/8"
                          if rep.cant_beams else "ไม่มี"))
    rep.items.append(Item("พื้นยื่น", rep.cant_slabs, True, ", ".join(f"ชั้น {k + 1} {nm}" for k, nm in cs[:4])
                          if cs else "ไม่มี"))
    return rep


def fill(data, rep: Report) -> list:
    """Makes what :func:`check` found missing and can be made: the stair between storeys, a roof, the
    library's sections. Returns the Thai lines of what was done (the model is rebuilt by the caller)."""
    from core import wanic_building as B
    done = []
    if "บันได" in rep.missing or "บันไดบางช่วงชั้น" in rep.missing:
        try:
            from core import wanic_stair_auto as SA
            stair, _r = SA.design(data)
            stair["src"] = "added"
            k = SA.apply(data, stair)
            done.append(f"สร้างบันไดอัตโนมัติ {k} ช่วงชั้น (ลูกตั้ง/ลูกนอนตามกฎหมาย)")
        except Exception as e:                           # noqa: BLE001 - said, never a crash
            done.append(f"สร้างบันไดไม่ได้: {e}")
    if "หลังคา" in rep.missing:
        s = data.setdefault("settings", {})
        s["roof"] = B.DEFAULT_SETTINGS.get("roof", "hip")
        done.append(f"ตั้งหลังคาทรง{B.ROOF_TYPES.get(s['roof'], s['roof'])} ความชัน {s.get('pitch', B.DEFAULT_SETTINGS.get('pitch'))}° ตามค่าเริ่มต้น")
    if any(m.startswith("หน้าตัด ") for m in rep.missing):
        lib = B.library_of(data)
        made = []
        E = B.elements(data)
        for key, role in (("footings", "F"), ("stumps", "PC"), ("columns", "C"), ("slabs", "S1")):
            for e in E[key]:
                if e.get("mark") not in lib and role in B.ROLE_DEFAULT and B.ROLE_DEFAULT[role] in lib:
                    e_mark = e["mark"]
                    data.setdefault("library", {})[e_mark] = dict(lib[B.ROLE_DEFAULT[role]])
                    lib[e_mark] = data["library"][e_mark]
                    made.append(e_mark)
        for b in E["beams"]:
            role = "GB" if b.get("ground") else "RB" if b.get("roof") else "B"
            if b.get("mark") not in lib and B.ROLE_DEFAULT.get(role) in lib:
                data.setdefault("library", {})[b["mark"]] = dict(lib[B.ROLE_DEFAULT[role]])
                lib[b["mark"]] = data["library"][b["mark"]]
                made.append(b["mark"])
        if made:
            done.append("เติมหน้าตัดที่ขาด " + ", ".join(sorted(set(made))[:8]) + " ตามแบบมาตรฐานของโปรแกรม")
    if "โมเดล 3 มิติ" in rep.missing:
        done.append("สร้างโมเดล 3 มิติ")
    return done
