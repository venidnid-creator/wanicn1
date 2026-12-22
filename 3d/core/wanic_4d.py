# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แสดงอาคาร 4D (owner, 3 Dec «เพิ่มอีก 1 ปุ่ม … แสดงอาคารที่สร้างให้โมเดลในรูป 4D สวยๆ อลังการ»):
the model built up day by day on the project's own CPM plan (:mod:`core.wanic_schedule`, from the priced
BOQ), so the 4D, the plan, the S-curve and the price are one.

Every generated piece is given the plan task that builds it and a step inside that task (piles before
footings before stumps; columns, then beams, then the slab of each floor; wall plates, trusses, purlins,
then the sheets and caps …). A task's days are shared evenly by its steps, a step's pieces come one
after the other from the bottom up and along the building, so the frame rises floor by floor exactly
when the plan says. Nothing here needs Qt: :mod:`core.wanic_4d_view` plays it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

#: kind words → (task key, step). The first match wins; "frame" becomes the floor's own frame task.
RULES = [
    (("grass", "terrain", "sign", "survey", "boundary", "fence_post_site"), "site", 0),
    (("pile",), "earth", 0),
    (("footing", "lean", "sand"), "earth", 1),
    (("stump",), "earth", 2),
    (("ground_beam",), "frame", 0),
    (("column", "stair_post"), "frame", 1),
    (("stair_beam", "beam", "lintel_beam"), "frame", 2),
    (("slab", "stair"), "frame", 3),
    (("headplate", "anchor"), "roof", 0),
    (("fishplate", "postcap"), "roof", 2),
    (("wallplate", "tiebeam", "tie", "plate"), "roof", 1),
    (("post", "strut", "brace", "rafter", "hip", "ridge", "valley", "fishplate", "truss", "king"), "roof", 2),
    (("purlin", "batten", "band"), "roof", 3),
    (("skin", "sheet", "tiles", "insul", "foil"), "roof", 4),
    (("cap", "flash", "barge", "fascia", "gable_board", "gable_frame", "gable", "infill", "ridge_vent"), "roof", 5),
    (("soffit",), "finish", 2),
    (("gutter", "downspout", "rain"), "outside", 1),
    (("wall", "stiffener", "lintel", "block", "brick"), "wall", 0),
    (("plaster", "render", "skim"), "wall", 1),
    (("conduit", "wire", "cable", "pipe", "drain", "vent", "panel", "meter", "rod", "earth_rod"), "mep", 0),
    (("light", "outlet", "switch", "socket", "lamp", "ac", "fan", "pump", "tank", "septic", "manhole",
      "tap", "valve", "heater", "toilet", "sink", "basin", "shower", "urinal", "sanitary", "wc"), "mep", 1),
    (("door", "window", "frame_", "glass", "louver", "opening", "grille", "rail"), "open", 0),
    (("ceiling_frame",), "finish", 0),
    (("ceiling",), "finish", 1),
    (("tile", "floor", "skirting", "finish", "counter", "cabinet", "furniture", "bed", "sofa"), "finish", 3),
    (("paint", "colour", "color"), "paint", 0),
    (("walk", "road", "drive", "path", "yard", "landscape", "tree", "plant", "porch", "fence", "gate",
      "car", "parking", "kerb", "curb", "lawn"), "outside", 0),
]

#: (key, Thai name) of the 4D's own milestones, in the order they happen — the HUD says what is going on.
STEP_NAMES = {
    ("site", 0): "เตรียมพื้นที่ ปักผัง",
    ("earth", 0): "ตอกเสาเข็ม", ("earth", 1): "ขุดดิน เทฐานราก", ("earth", 2): "หล่อตอม่อ",
    ("frame", 0): "หล่อคานคอดิน", ("frame", 1): "หล่อเสา", ("frame", 2): "หล่อคาน", ("frame", 3): "เทพื้น ค.ส.ล.",
    ("roof", 0): "เพลทหัวเสา", ("roof", 1): "อะเส ขื่อ", ("roof", 2): "โครงหลังคา จันทัน",
    ("roof", 3): "แป", ("roof", 4): "มุงหลังคา", ("roof", 5): "ครอบ ปั้นลม เชิงชาย",
    ("wall", 0): "ก่อผนัง", ("wall", 1): "ฉาบปูน",
    ("mep", 0): "เดินท่อ เดินสายไฟ", ("mep", 1): "ติดตั้งดวงโคม สุขภัณฑ์ ปรับอากาศ",
    ("open", 0): "ติดตั้งประตู หน้าต่าง",
    ("finish", 0): "โครงฝ้า", ("finish", 1): "ฝ้าเพดาน", ("finish", 2): "ฝ้าชายคา", ("finish", 3): "งานพื้น",
    ("paint", 0): "ทาสี",
    ("outside", 0): "งานภายนอก ทางเดิน", ("outside", 1): "รางน้ำ ท่อลง",
    ("other", 0): "งานอื่น ๆ",
}

#: the colours the masonry passes through before its paint (owner: «สวยๆ อลังการ» — it looks built)
BRICK = (0.72, 0.36, 0.24)
CEMENT = (0.66, 0.66, 0.63)
GLOW = (1.00, 0.62, 0.16)            # a piece in the making


def classify(part: str, kind: str, mark: str = "") -> tuple:
    """(task key, step) of a generated piece by its part and kind."""
    k = (kind or "").lower()
    if k == "beam" and str(mark or "").upper().startswith("GB"):
        k = "ground_beam"
    for words, task, step in RULES:
        if part == "roof" and task in ("site", "earth", "frame", "wall"):
            continue                                 # a roof's tie beam / post is the roof frame's
        if any(w == k or w in k for w in words):
            return task, step
    if part == "roof":
        return "roof", 5
    return "other", 0


@dataclass
class Piece:
    ref: object                      # whatever the caller keeps (a Group)
    task: str
    step: int
    zc: float
    sweep: float
    floor: int = 0
    day: float = 0.0                 # the day it is in place
    start: float = 0.0               # the day work on it begins (it glows from here to ``day``)


@dataclass
class Timeline:
    pieces: list
    days: float
    tasks: list                                      # the plan's tasks with days (for the HUD's Gantt)
    steps: list = field(default_factory=list)        # [(start, end, task key, step, Thai name)]
    week: int = 6
    value: float = 0.0
    plan: object = None

    def shown(self, day: float) -> list:
        return [p for p in self.pieces if p.day <= day + 1e-9]

    def doing(self, day: float) -> list:
        """The milestones under way on ``day`` (names, in order)."""
        out = []
        for s0, s1, _t, _k, name in self.steps:
            if s0 - 1e-9 <= day < s1 and name not in out:
                out.append(name)
        return out

    def progress(self, day: float) -> float:
        if self.plan is not None and getattr(self.plan, "days", 0):
            return 100.0 if day >= self.days - 1e-9 else round(self.plan.progress(day), 6)
        return 100.0 * min(1.0, day / self.days) if self.days else 100.0


def floors_of(bases: list, zc: float) -> int:
    """The floor a piece whose centre is at ``zc`` belongs to (0 = ground floor): the number of floor
    bases at or below it, less one."""
    return max(0, sum(1 for b in bases if b <= zc + 1e-6) - 1)


def build(items, plan=None, week: int = 6) -> Timeline:
    """The 4D timeline. ``items``: [(ref, part, kind, mark, (xmin, ymin, zmin, xmax, ymax, zmax))];
    ``plan``: a :class:`core.wanic_schedule.Plan` (None → a plain plan of default durations)."""
    cols = sorted({round(b[2], 2) for _r, _p, k, _m, b in items if (k or "") == "column"})
    bases = []
    for z in cols:                                   # the floor bases: the columns' feet, merged
        if not bases or z - bases[-1] > 1.0:
            bases.append(z)
    if not bases:
        bases = [0.0]
    pieces = []
    for ref, part, kind, mark, b in items:
        task, step = classify(part, kind, mark)
        zc = (b[2] + b[5]) / 2
        p = Piece(ref, task, step, zc, (b[0] + b[3]) / 2 + 0.35 * (b[1] + b[4]) / 2, floors_of(bases, zc))
        if task == "frame" and step == 0:
            p.floor = 0
        pieces.append(p)
    spans = _spans(plan, pieces, week)
    steps = []
    by_task: dict = {}
    for p in pieces:
        key = p.task
        if p.task == "frame":
            key = f"frame{p.floor}" if f"frame{p.floor}" in spans else ("frame" if "frame" in spans else
                                                                         _last_frame(spans, p.floor))
        p.task = key
        by_task.setdefault(key, []).append(p)
    for key, ps in by_task.items():
        s0, s1 = spans.get(key) or spans.get(key.rstrip("0123456789")) or (0.0, 1.0)
        if s1 <= s0:
            s1 = s0 + 1.0
        subs = sorted({p.step for p in ps})
        share = (s1 - s0) / len(subs)
        base = key.rstrip("0123456789")
        for i, st in enumerate(subs):
            a, z = s0 + share * i, s0 + share * (i + 1)
            group = sorted((p for p in ps if p.step == st), key=lambda q: (round(q.zc, 1), q.sweep))
            n = len(group)
            for j, p in enumerate(group):
                p.start = a + (z - a) * j / n
                p.day = a + (z - a) * (j + 1) / n
            name = STEP_NAMES.get((base, st), STEP_NAMES[("other", 0)])
            if base == "frame" and len(bases) > 1:
                name += f" ชั้น {int(key[5:] or 0) + 1}" if key[5:].isdigit() else ""
            steps.append((a, z, key, st, name))
    steps.sort()
    total = max([s1 for _s0, s1, *_r in steps] + [float(getattr(plan, "days", 0) or 0)], default=0.0)
    tasks = [t for t in (getattr(plan, "tasks", None) or []) if getattr(t, "days", 0)] or _plain_tasks(steps)
    value = sum(float(getattr(t, "value", 0) or 0) for t in tasks)
    return Timeline(pieces, total, tasks, steps, int(getattr(plan, "week", week) or week), value, plan)


@dataclass
class _Bar:
    key: str
    name: str
    es: float
    ef: float
    critical: bool = False
    value: float = 0.0

    @property
    def days(self):
        return self.ef - self.es


def _plain_tasks(steps) -> list:
    """The Gantt rows when there is no priced plan: one bar a task, from its steps, in the plan's order."""
    from core.wanic_schedule import LOGIC
    names = {k: n for k, n, *_r in LOGIC}
    span: dict = {}
    for s0, s1, key, _st, _n in steps:
        a, b = span.get(key, (s0, s1))
        span[key] = (min(a, s0), max(b, s1))
    out = []
    for key, (a, b) in sorted(span.items(), key=lambda kv: (kv[1][0], kv[1][1])):
        base = key.rstrip("0123456789")
        name = names.get(base, STEP_NAMES[("other", 0)])
        if base == "frame" and key[5:].isdigit() and sum(k.startswith("frame") for k in span) > 1:
            name = f"โครงสร้าง ค.ส.ล. ชั้น {int(key[5:]) + 1}"
        out.append(_Bar(key, name, a, b))
    return out


def _last_frame(spans, floor):
    keys = sorted((k for k in spans if k.startswith("frame") and k[5:].isdigit()), key=lambda k: int(k[5:]))
    if not keys:
        return "frame"
    return keys[min(floor, len(keys) - 1)]


#: the plain plan when there is no priced BOQ: days of each task and what it follows (the usual order)
PLAIN = [("site", 5, ()), ("earth", 15, ("site",)), ("frame", 30, ("earth",)), ("roof", 15, ("frame",)),
         ("wall", 25, ("frame",)), ("mep", 15, ("wall",)), ("open", 8, ("wall",)), ("finish", 15, ("wall", "roof")),
         ("paint", 8, ("finish", "open")), ("outside", 10, ("wall",)), ("other", 5, ("frame",))]


def _spans(plan, pieces, week) -> dict:
    """task key → (start day, end day): the plan's own early start / finish."""
    out = {}
    for t in getattr(plan, "tasks", None) or []:
        if getattr(t, "days", 0):
            out[t.key] = (float(t.es), float(t.ef))
    if out:
        # a task the plan has no money for but the model has pieces of: just after what it follows
        for key, days, after in PLAIN:
            if key not in out and any(p.task == key for p in pieces):
                if key == "frame" and any(k.startswith("frame") for k in out):
                    continue
                s = max([out[a][1] for a in after if a in out] + [0.0])
                out[key] = (s, s + max(1.0, days / 5))
        return out
    nfl = max([p.floor for p in pieces if p.task == "frame"] + [0]) + 1
    for key, days, after in PLAIN:
        s = max([out[a][1] for a in after if a in out] + [0.0])
        if key == "frame":
            for k in range(nfl):
                out[f"frame{k}"] = (s, s + days)
                s += days
            out["frame"] = (out["frame0"][0], s)
            continue
        out[key] = (s, s + days)
    return out


def date_of(start_iso: str, day: float, week: int = 6) -> str:
    """The calendar date of working day ``day`` from ``start_iso`` (YYYY-MM-DD), Sundays off for a 6-day
    week (Saturdays too for 5), in Thai (พ.ศ.)."""
    import datetime as dt
    try:
        d = dt.date.fromisoformat(start_iso)
    except Exception:
        return ""
    off = {6} if week == 6 else ({5, 6} if week == 5 else set())
    n = int(math.floor(day))
    while d.weekday() in off:
        d += dt.timedelta(days=1)
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() not in off:
            n -= 1
    months = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")
    return f"{d.day} {months[d.month - 1]} {d.year + 543}"


# -- ลำดับขั้นตอนการก่อสร้าง (owner, 3 Dec «อ่านจากหลังคาถึงเสาเข็มหรือเสาเข็มถึงหลังคาก็ได้ แต่การสร้าง
#    ให้สร้างจากเสาเข็มถึงหลังคา … ลำดับขั้นตอนการก่อสร้างมาได้เลย») ----------------------------------------
#: the build order, one step after the other, never two at once: (task, step, per floor?, working days).
#: Piles → footings → stumps → ground beams; then each floor's columns, beams and slab, floor by floor
#: from the bottom up; then the roof from the head plates to the caps; then each floor's walls and
#: plaster; then the services, doors and windows, ceilings, floors, paint and the outside works.
SEQUENCE = [
    ("site", 0, False, 3), ("earth", 0, False, 5), ("earth", 1, False, 6), ("earth", 2, False, 4),
    ("frame", 0, False, 6), ("frame", 4, False, 4),
    ("frame", 1, True, 5), ("frame", 2, True, 6), ("frame", 3, True, 5),
    ("roof", 0, False, 1), ("roof", 1, False, 3), ("roof", 2, False, 5), ("roof", 3, False, 3),
    ("roof", 4, False, 4), ("roof", 5, False, 2),
    ("wall", 0, True, 8), ("wall", 1, True, 8),
    ("mep", 0, False, 6), ("open", 0, False, 5), ("mep", 1, False, 4),
    ("finish", 0, False, 3), ("finish", 1, False, 4), ("finish", 2, False, 2), ("finish", 3, False, 6),
    ("paint", 0, False, 6), ("outside", 0, False, 5), ("outside", 1, False, 2), ("other", 0, False, 2),
]

#: the Gantt's rows in the sequence mode: (task, per floor?, Thai name)
_SEQ_ROWS = {"site": "เตรียมพื้นที่", "earth": "เสาเข็ม ฐานราก ตอม่อ", "frame": "โครงสร้าง ค.ส.ล.",
             "roof": "งานหลังคา", "wall": "ผนัง ฉาบปูน", "mep": "งานระบบ", "open": "ประตู หน้าต่าง",
             "finish": "ฝ้า พื้น", "paint": "ทาสี", "outside": "งานภายนอก", "other": "งานอื่น ๆ"}


def _seq_name(task, step, floor, nfl) -> str:
    if (task, step) == ("frame", 4):
        return "เทพื้นชั้นล่าง (ชั้น 1)"
    name = STEP_NAMES.get((task, step), STEP_NAMES[("other", 0)])
    if task == "frame" and step in (2, 3):                    # beams and slab sit on top of the floor
        if floor == nfl - 1:
            return "หล่อคานรับหลังคา" if step == 2 else f"{name} ดาดฟ้า"
        return f"{name} ชั้น {floor + 2}"
    if floor is not None and nfl > 1:
        return f"{name} ชั้น {floor + 1}"
    return name


def sequence(items, week: int = 6) -> Timeline:
    """The building put up in the strict construction order of :data:`SEQUENCE` — from the piles to the
    roof, floor by floor, one step at a time (no overlap), each step's pieces from the bottom up and
    along the building. Same ``items`` as :func:`build`; the HUD reads «ขั้นที่ n/N: …»."""
    probe = build(items, None, week)                          # the floors and the task of every piece
    feet = [b[2] for _r, _p, k, _m, b in items if (k or "") == "column"]
    ground = min(feet) if feet else 0.0
    by: dict = {}
    for p in probe.pieces:
        task = p.task.rstrip("0123456789")
        p.task = task
        if task == "frame" and p.step == 3 and p.zc < ground + 0.8:
            p.step = 4                                        # the ground-floor slab: right after the ground beams
        by.setdefault((task, p.step), []).append(p)
    nfl = max([p.floor for p in probe.pieces if p.task in ("frame", "wall")] + [0]) + 1
    order, i = [], 0
    while i < len(SEQUENCE):
        task, step, per_floor, days = SEQUENCE[i]
        if not per_floor:
            ps = by.pop((task, step), [])
            if ps:
                order.append((task, step, None, days, ps))
            i += 1
            continue
        block = []                                    # consecutive per-floor steps go floor by floor
        while i < len(SEQUENCE) and SEQUENCE[i][2]:
            block.append(SEQUENCE[i])
            i += 1
        got = {(t, st): by.pop((t, st), []) for t, st, _f, _d in block}
        floors = sorted({p.floor for ps in got.values() for p in ps})
        for f in floors:
            for t, st, _f, d in block:
                ps = [p for p in got[(t, st)] if p.floor == f]
                if ps:
                    order.append((t, st, f, d, ps))
    for (task, step), ps in sorted(by.items()):              # anything not in the list: at the end
        order.append((task, step, None, 2, ps))
    steps, rows, day = [], {}, 0.0
    n = len(order)
    for i, (task, step, floor, days, ps) in enumerate(order):
        a, z = day, day + float(days)
        group = sorted(ps, key=lambda q: (round(q.zc, 1), q.sweep))
        for j, p in enumerate(group):
            p.start = a + (z - a) * j / len(group)
            p.day = a + (z - a) * (j + 1) / len(group)
            p.task = task
        key = f"{task}{floor}" if floor is not None else task
        steps.append((a, z, key, step, f"ขั้นที่ {i + 1}/{n}: {_seq_name(task, step, floor, nfl)}"))
        r0, r1 = rows.get(task, (a, z))
        rows[task] = (min(r0, a), max(r1, z))
        day = z
    tasks = [_Bar(k, _SEQ_ROWS.get(k, STEP_NAMES[("other", 0)]), a, b)
             for k, (a, b) in sorted(rows.items(), key=lambda kv: kv[1])]
    return Timeline(probe.pieces, day, tasks, steps, week, 0.0, None)


def sequence_text(items) -> list:
    """The numbered build steps of this model (Thai), for the import dialog and the HUD."""
    tl = sequence(items)
    return [s[4] for s in tl.steps]
