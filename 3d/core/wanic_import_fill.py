"""แบบต้นฉบับไม่สมบูรณ์ — โปรแกรมสร้างส่วนที่ขาดให้ (owner, 3 Dec: «อ่านไฟล์ทั้ง .pdf .dxf .dwg เมื่อขึ้น 3D แล้ว
พบว่ายังมีบางส่วน … ที่ยังไม่ได้สร้าง หรือไฟล์ต้นฉบับสร้างไม่ครบ ผมต้องการให้คุณสร้างขึ้นได้เลย โดยแจ้งผู้ใช้ว่า
ไฟล์ที่ส่งมายังไม่สมบูรณ์ มีอะไรบ้าง … ใส่ในหมายเหตุการถอดแบบว่า สร้างเพิ่มเติม ไม่มีในต้นฉบับ จากนั้นก็ให้
ดำเนินการต่อในโปรแกรมเราได้ทั้งหมด»).

After an imported plan becomes the building, :func:`complete` looks for what a buildable house needs and the
drawing did not give, adds it, and lists it:

* a floor between two drawn floors with no plan → the floor below repeated;
* a room with no door → a door to its largest neighbour (a wet room to a dry one), else to the outside;
* a ground floor with no way in → a front door on the living room's (else the largest room's) outside wall;
* a habitable room with no window on its outside walls → a window; a wet room → a vent window;
* two storeys or more with no stair → the automatic stair (balanced risers, within the law);
* no roof plan, no structural sheets, no electrical / sanitary sheets → the program's own (designed and
  calculated by it), each said so.

Every added door, window and stair carries ``"src": "added"``; the list goes to
``data["drawing_info"]["import_added"]``, which the BOQ turns into its notes and the notes of the lines it
touches: «สร้างเพิ่มเติม ไม่มีในต้นฉบับ».
"""
from __future__ import annotations

import copy
import re

ADDED = "สร้างเพิ่มเติม ไม่มีในต้นฉบับ"
FIXED = "ได้แก้ไขให้แล้ว (ต้นฉบับวางผิด)"
SNAP_M = 0.50                   # an opening this near a room's edge is moved onto it; farther, it is removed
TOL = 0.06
_WET = re.compile(r"ห้องน้ำ|ส้วม|สุขา|ซักล้าง|WC|TOILET|BATH", re.I)
_LIVE = re.compile(r"นอน|นั่งเล่น|รับแขก|ครัว|ทำงาน|พระ|อาหาร|อเนกประสงค์|BED|LIVING|KITCHEN|DINING|STUDY", re.I)
_FRONT = re.compile(r"นั่งเล่น|รับแขก|โถง|อเนกประสงค์|LIVING|HALL|FOYER", re.I)
_OUT = re.compile(r"ระเบียง|จอดรถ|ซักล้าง|ลาน|BALCONY|TERRACE|CARPORT|PORCH", re.I)

#: BOQ lines each kind of addition touches: (its categories — None any —, the words in the line)
BOQ_KEYS = {
    "door": ({8}, r"ประตู"),
    "window": ({8}, r"หน้าต่าง|ช่องแสง|บานเกล็ด|W\d"),
    "stair": (None, r"บันได"),
    "roof": ({5, 7}, r""),
    "structure": ({3, 4}, r""),
    "elec": ({12}, r""),
    "sani": ({11}, r""),
    "fix": ({8}, r"ประตู|หน้าต่าง|ช่องแสง|W\d|D\d"),
}


# ---------------------------------------------------------------- geometry of the rooms

def _edges(r):
    x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"]
    return [("x", y0, x0, x1), ("x", y1, x0, x1), ("y", x0, y0, y1), ("y", x1, y0, y1)]


def _shared(r, q):
    """Intervals of r's edges lying on q's edges: [(axis, c, a, b)]."""
    out = []
    for ax, c, a, b in _edges(r):
        for ax2, c2, a2, b2 in _edges(q):
            if ax == ax2 and abs(c - c2) <= TOL:
                lo, hi = max(a, a2), min(b, b2)
                if hi - lo > TOL:
                    out.append((ax, c, lo, hi))
    return out


def _outside(r, rooms):
    """The parts of r's edges no other room lies against: [(axis, c, a, b)]."""
    out = []
    for ax, c, a, b in _edges(r):
        cover = sorted((lo, hi) for q in rooms if q is not r for (ax2, c2, lo, hi) in _shared(r, q)
                       if ax2 == ax and abs(c2 - c) <= TOL)
        cur = a
        for lo, hi in cover:
            if lo > cur + TOL:
                out.append((ax, c, cur, lo))
            cur = max(cur, hi)
        if b > cur + TOL:
            out.append((ax, c, cur, b))
    return out


def _on_edge(r, o) -> bool:
    for ax, c, a, b in _edges(r):
        u, v = (o["x"], o["y"]) if ax == "x" else (o["y"], o["x"])
        if abs(v - c) <= TOL * 2 and a - TOL <= u <= b + TOL:
            return True
    return False


def _place(iv, w, openings):
    """A centre on the interval clear of the openings already on that line (0.15 from its ends), or None."""
    ax, c, a, b = iv
    lo, hi = a + 0.15 + w / 2, b - 0.15 - w / 2
    if hi < lo - 1e-9:
        return None
    taken = []
    for o in openings:
        u, v = (o["x"], o["y"]) if ax == "x" else (o["y"], o["x"])
        if abs(v - c) <= TOL * 2:
            taken.append((u, float(o.get("w") or 0.9)))
    mid = (lo + hi) / 2
    cands = sorted({round(lo + (hi - lo) * t / 8, 3) for t in range(9)}, key=lambda u: abs(u - mid))
    for u in cands:
        if all(abs(u - tu) >= (w + tw) / 2 + 0.10 for tu, tw in taken):
            return (u, c) if ax == "x" else (c, u)
    return None


def _opening(kind, xy, w, n):
    if kind == "door":
        style, h = ("D1" if w >= 0.85 else "D2" if w >= 0.75 else "D3"), 2.0
    else:
        style, h = "W1", (0.6 if w < 0.8 else 1.1)
    return {"id": f"add{kind[0]}{n}", "type": kind, "style": style, "x": round(xy[0], 3), "y": round(xy[1], 3),
            "w": w, "h": h, "src": "added"}


def _label(r) -> str:
    return r.get("name") or "ห้องไม่มีชื่อ"


# ---------------------------------------------------------------- the check

def complete(d: dict, pages=None, roof_found: bool | None = None, source: str = "PDF") -> list:
    """Adds what the imported drawing left out; returns (and keeps in ``drawing_info``) the list
    [{"kind", "floor", "what", "detail"}]."""
    added: list = []
    floors = d.get("floors") or []
    n_add = [0]

    def note(kind, floor, what, detail, style=None):
        added.append({"kind": kind, "floor": floor, "what": what, "detail": detail, "style": style})

    # 1. a floor with no plan between drawn floors: the one below repeated
    top = max((k for k, f in enumerate(floors) if f.get("rooms")), default=-1)
    for k in range(1, top):
        if not floors[k].get("rooms") and floors[k - 1].get("rooms"):
            src = floors[k - 1]
            floors[k]["rooms"] = [dict(copy.deepcopy(r), id=f"{r.get('id', 'r')}_c{k}", src="added")
                                  for r in src["rooms"]]
            floors[k]["openings"] = [dict(copy.deepcopy(o), id=f"{o.get('id', 'o')}_c{k}", src="added")
                                     for o in src.get("openings") or []
                                     if not (o["type"] == "door" and _front_door(src, o))]
            note("floor", k, f"แปลนชั้น {k + 1}", f"ไม่มีแปลนชั้นนี้ในต้นฉบับ — ใช้ผังเดียวกับชั้น {k}")
    # 1b. what the drawing put in the wrong place — corrected (owner, 3 Dec «สิ่งที่ยังไม่ได้ทำ ให้แก้ไข
    #     และทำได้เลย โดยแจ้งในหมายเหตุว่า ได้แก้ไขให้แล้ว»)
    for k, f in enumerate(floors):
        rooms = f.get("rooms") or []
        if rooms:
            _fix_openings(k, f, rooms, note)
    # 2–4. doors and windows
    for k, f in enumerate(floors):
        rooms = f.get("rooms") or []
        if not rooms:
            continue
        ops = f.setdefault("openings", [])
        for r in rooms:
            if any(o["type"] == "door" for o in ops if _on_edge(r, o)):
                continue
            wet = bool(_WET.search(r.get("name") or ""))
            w = 0.7 if wet else 0.8
            nbrs = []
            for q in rooms:
                if q is r:
                    continue
                for iv in _shared(r, q):
                    dry = not _WET.search(q.get("name") or "")
                    nbrs.append(((dry, q["w"] * q["d"], iv[3] - iv[2]), iv, q))
            nbrs.sort(key=lambda t: t[0], reverse=True)
            put = None
            for _key, iv, q in nbrs:
                xy = _place(iv, w, ops)
                if xy:
                    put = (xy, f"สู่{_label(q)}")
                    break
            if put is None:
                for iv in sorted(_outside(r, rooms), key=lambda iv: -(iv[3] - iv[2])):
                    xy = _place(iv, w, ops)
                    if xy:
                        put = (xy, "ออกภายนอก")
                        break
            if put:
                n_add[0] += 1
                ops.append(_opening("door", put[0], w, n_add[0]))
                note("door", k, f"ประตู {_label(r)}", f"กว้าง {w:.2f} ม. {put[1]} — ห้องนี้ไม่มีประตูในต้นฉบับ",
                     ops[-1]["style"])
        if k == 0 and not any(o["type"] == "door" and _front_door(f, o) for o in ops):
            cands = sorted(rooms, key=lambda r: (bool(_FRONT.search(r.get("name") or "")),
                                                 not _WET.search(r.get("name") or ""), r["w"] * r["d"]),
                           reverse=True)
            done = False
            for r in cands:
                for iv in sorted(_outside(r, rooms), key=lambda iv: (iv[0] == "x" and iv[1] <= r["y"] + TOL,
                                                                     iv[3] - iv[2]), reverse=True):
                    xy = _place(iv, 0.9, ops)
                    if xy:
                        n_add[0] += 1
                        ops.append(_opening("door", xy, 0.9, n_add[0]))
                        note("door", k, "ประตูทางเข้าหลัก", f"กว้าง 0.90 ม. ที่{_label(r)} — ต้นฉบับไม่มีประตูออกภายนอก",
                             ops[-1]["style"])
                        done = True
                        break
                if done:
                    break
        for r in rooms:
            name = r.get("name") or ""
            wet = bool(_WET.search(name))
            if _OUT.search(name) and not wet:
                continue                                 # a terrace or carport is open already
            if not (wet or _LIVE.search(name) or not name):
                continue
            if any(o["type"] == "window" for o in ops if _on_edge(r, o)):
                continue
            w = 0.6 if wet else 1.2
            for iv in sorted(_outside(r, rooms), key=lambda iv: -(iv[3] - iv[2])):
                xy = _place(iv, w, ops) or (None if wet else _place(iv, 0.8, ops))
                if xy:
                    ww = w if _place(iv, w, ops) else 0.8
                    n_add[0] += 1
                    ops.append(_opening("window", xy, ww, n_add[0]))
                    note("window", k, f"{'ช่องแสง/ระบายอากาศ' if wet else 'หน้าต่าง'} {_label(r)}",
                         f"กว้าง {ww:.2f} ม. ผนังด้านนอก — ห้องนี้ไม่มีหน้าต่างในต้นฉบับ", ops[-1]["style"])
                    break
    # 5. stairs
    try:
        from core import wanic_stair_auto as SA
        if SA.needs_stairs(d) and not any(f.get("stairs") for f in floors):
            stair, rep = SA.design(d)
            stair["src"] = "added"
            n = SA.apply(d, stair)
            note("stair", 0, "บันได", f"ต้นฉบับไม่มีบันได — สร้างบันไดอัตโนมัติ {n} ช่วงชั้น "
                 f"(ลูกตั้ง/ลูกนอนตามกฎหมาย{'' if rep.get('ok', True) else ' — ตรวจตำแหน่งอีกครั้ง'})")
    except Exception:                                    # noqa: BLE001 - the stair tool says why on its own
        pass
    # 6. what the drawing set did not include at all
    titles = " ".join((getattr(p, "title", "") or "") for p in (pages or []))
    if roof_found is False:
        note("roof", None, "หลังคา", "ไม่มีแปลนหลังคาในต้นฉบับ — ทรง ความชัน วัสดุมุง โครงหลังคา ใช้ค่าในแท็บ "
             "«หลังคา → เสาเข็ม» ออกแบบโดยโปรแกรม")
    if pages is not None and not re.search(r"โครงสร้าง|STRUCT|ฐานราก|FOUNDATION|เสาเข็ม|คาน|BEAM|\bS-?\d", titles, re.I):
        note("structure", None, "โครงสร้าง (เสา คาน พื้น ฐานราก เสาเข็ม)",
             "ไม่มีแบบโครงสร้างในต้นฉบับ — ออกแบบและคำนวณโดยโปรแกรม (ดูรายการคำนวณ)")
    if not any(f.get("elec") or any(r_["type"] == "conduit" for r_ in f.get("runs") or []) for f in floors):
        note("elec", None, "งานไฟฟ้า", "ไม่มีแบบไฟฟ้าในต้นฉบับ — ดวงโคม สวิตช์ เต้ารับ ตู้ไฟ สายและท่อ วางตามเกณฑ์ของโปรแกรม")
    wet_any = any(_WET.search(r.get("name") or "") for f in floors for r in f.get("rooms") or [])
    if wet_any and not any(f.get("fixtures") or any(r_["type"] != "conduit" for r_ in f.get("runs") or [])
                           for f in floors):
        note("sani", None, "งานสุขาภิบาล", "ไม่มีแบบสุขาภิบาลในต้นฉบับ — สุขภัณฑ์ ท่อประปา ท่อน้ำทิ้ง ถังบำบัด "
             "วางตามเกณฑ์ของโปรแกรม")
    info = d.setdefault("drawing_info", {})
    info["import_added"] = added
    info["import_source"] = source
    return added


def _nearest_edge(rooms, o):
    """(distance, the point on the nearest room edge) for an opening."""
    best = None
    for r in rooms:
        for ax, c, a, b in _edges(r):
            u, v = (o["x"], o["y"]) if ax == "x" else (o["y"], o["x"])
            uu = min(max(u, a), b)
            dist = ((u - uu) ** 2 + (v - c) ** 2) ** 0.5
            pt = (uu, c) if ax == "x" else (c, uu)
            if best is None or dist < best[0]:
                best = (dist, pt)
    return best


def _line_of(rooms, o):
    """(axis, c, a, b): the stretch of wall (the union of the room edges on that line) the opening lies in."""
    hits = []
    for r in rooms:
        for ax, c, a, b in _edges(r):
            u, v = (o["x"], o["y"]) if ax == "x" else (o["y"], o["x"])
            if abs(v - c) <= TOL * 2 and a - TOL <= u <= b + TOL:
                hits.append((abs(v - c), ax, c, a, b))
    if not hits:
        return None
    _dv, ax, c, lo, hi = min(hits)                      # the wall it lies on (near a corner: the nearer one)
    grown = True
    while grown:                                         # walls continue across the next room's edge
        grown = False
        for q in rooms:
            for ax2, c2, a2, b2 in _edges(q):
                if ax2 == ax and abs(c2 - c) <= TOL and a2 <= hi + TOL and b2 >= lo - TOL and \
                        (a2 < lo - 1e-6 or b2 > hi + 1e-6):
                    lo, hi = min(lo, a2), max(hi, b2)
                    grown = True
    return ax, c, lo, hi
    return None


def _fix_openings(k, f, rooms, note):
    """Openings off the walls moved onto them (or removed), overlapping ones removed, ones running past the
    wall's end pulled in, and an upper floor's door to the open air (no balcony) made a window."""
    keep = []
    kind_th = {"door": "ประตู", "window": "หน้าต่าง"}
    for o in f.get("openings") or []:
        what = f"{kind_th.get(o['type'], 'ช่องเปิด')} {o.get('style', '')} กว้าง {float(o.get('w') or 0):.2f} ม."
        if not any(_on_edge(r, o) for r in rooms):
            near = _nearest_edge(rooms, o)
            if near and near[0] <= SNAP_M:
                o["x"], o["y"] = round(near[1][0], 3), round(near[1][1], 3)
                o["src"] = "fixed"
                note("fix", k, what, f"ไม่อยู่บนแนวผนัง (ห่าง {near[0]:.2f} ม.) — ย้ายเข้าแนวผนังให้แล้ว", o.get("style"))
            else:
                note("fix", k, what, "ลอยอยู่นอกผนังทุกด้าน — ตัดออกให้แล้ว")
                continue
        line = _line_of(rooms, o)
        if line:
            ax, c, a, b = line
            w = float(o.get("w") or 0.9)
            if w > b - a - 0.2:
                o["w"] = w = round(max(b - a - 0.2, 0.5), 2)
                o["src"] = "fixed"
                note("fix", k, what, f"กว้างกว่าผนัง — ลดเหลือ {w:.2f} ม. ให้แล้ว", o.get("style"))
            u = o["x"] if ax == "x" else o["y"]
            uu = min(max(u, a + 0.1 + w / 2), b - 0.1 - w / 2)
            if abs(uu - u) > 1e-3:
                if ax == "x":
                    o["x"] = round(uu, 3)
                else:
                    o["y"] = round(uu, 3)
                o["src"] = "fixed"
                note("fix", k, what, f"เลยปลายผนัง — เลื่อนเข้ามา {abs(uu - u):.2f} ม. ให้แล้ว", o.get("style"))
            clash = next((q for q in keep if (line == _line_of(rooms, q)) and
                          abs(((q["x"] - o["x"]) if ax == "x" else (q["y"] - o["y"]))) <
                          (float(q.get("w") or 0.9) + w) / 2 - 0.02), None)
            if clash is not None:
                note("fix", k, what, f"ซ้อนทับกับ{kind_th.get(clash['type'], 'ช่องเปิด')}อีกบาน — ตัดออกให้แล้ว")
                continue
        if k >= 1 and o["type"] == "door" and _front_door(f, o):
            o.update(type="window", style="W1", w=min(float(o.get("w") or 0.9), 1.2), h=1.1, src="fixed")
            note("fix", k, what, "ประตูชั้นบนเปิดออกภายนอกโดยไม่มีระเบียงรองรับ — เปลี่ยนเป็นหน้าต่างให้แล้ว", "W1")
        keep.append(o)
    f["openings"] = keep


def _front_door(f, o) -> bool:
    """A door on an outside wall of the floor."""
    rooms = f.get("rooms") or []
    for r in rooms:
        for ax, c, a, b in _outside(r, rooms):
            u, v = (o["x"], o["y"]) if ax == "x" else (o["y"], o["x"])
            if abs(v - c) <= TOL * 2 and a - TOL <= u <= b + TOL:
                return True
    return False


def report(added: list, source: str = "PDF") -> str:
    """The message to the user: the file is incomplete, what was missing, what the program made — and what the
    file had in the wrong place, corrected."""
    if not added:
        return ""
    made = [a for a in added if a["kind"] not in ("fix", "estimate")]
    fixed = [a for a in added if a["kind"] == "fix"]
    est = [a for a in added if a["kind"] == "estimate"]
    head = f"ไฟล์ {source} ที่นำเข้ายังไม่สมบูรณ์ — "
    head += " · ".join(x for x in (f"สร้างส่วนที่ขาดให้แล้ว {len(made)} รายการ" if made else "",
                                    f"แก้ไขส่วนที่วางผิดให้แล้ว {len(fixed)} รายการ" if fixed else "",
                                    f"ประมาณขนาดที่แบบไม่ได้เขียนเป็นตัวเลข {len(est)} รายการ" if est else "")
                       if x)
    lines = [head + ":"]
    for title, group in (("ส่วนที่ขาด — สร้างเพิ่มเติม", made), ("ส่วนที่วางผิด — ได้แก้ไขให้แล้ว", fixed),
                         ("ประมาณ — แบบไม่ได้เขียนเป็นตัวเลข (คำนวณโครงสร้างใหม่ทุกรายการ จะปรับให้ถูกต้อง)",
                          est)):
        if not group:
            continue
        lines.append(f"【{title}】")
        for a in group:
            fl = f"ชั้น {a['floor'] + 1}: " if a.get("floor") is not None else ""
            lines.append(f"• {fl}{a['what']} — {a['detail']}")
    lines.append(f"BOQ มีหมายเหตุ «{ADDED}» / «{FIXED}» ทุกรายการที่เกี่ยวข้อง · แก้ไข ย้าย หรือลบได้ตามปกติ "
                 "แล้วคำนวณโครงสร้าง ถอดแบบ ส่งออกแบบต่อได้ทั้งหมด")
    return "\n".join(lines)


def boq_notes(data, lines: list, notes: list) -> None:
    """The bill's notes: the list, and on every line an addition touches «สร้างเพิ่มเติม ไม่มีในต้นฉบับ»."""
    added = ((data or {}).get("drawing_info") or {}).get("import_added") or []
    if not added:
        return
    kinds: dict = {}
    for a in added:
        kinds.setdefault(a["kind"], []).append(a)
    for kind, items in kinds.items():
        if kind not in BOQ_KEYS:
            continue
        cats, pat = BOQ_KEYS[kind]
        styles = sorted({a["style"] for a in items if a.get("style")})
        if styles:                                        # only the door / window types that were added
            pat = rf"^(?:{'|'.join(map(re.escape, styles))})\b"
        rx = re.compile(pat)
        what = ", ".join(sorted({a["what"] for a in items}))
        n = len(items)
        for ln in lines:
            if (cats is None or ln.get("cat") in cats) and rx.search(str(ln.get("desc") or "")):
                if kind == "fix":
                    tag = f"{FIXED} {n} รายการ"
                else:
                    tag = f"{ADDED} (" + ({"door": f"ประตู {n} ชุด", "window": f"หน้าต่าง/ช่องแสง {n} ชุด"}
                                           .get(kind) or what) + ")"
                if tag not in (ln.get("note") or ""):
                    ln["note"] = (ln["note"] + " · " if ln.get("note") else "") + tag
    src = ((data or {}).get("drawing_info") or {}).get("import_source") or "ต้นฉบับ"
    def where(a):
        return (f"ชั้น {a['floor'] + 1} " if a.get("floor") is not None else "") + a["what"]
    made = [a for a in added if a["kind"] not in ("fix", "estimate")]
    fixed = [a for a in added if a["kind"] == "fix"]
    est = [a for a in added if a["kind"] == "estimate"]
    if est:
        notes.append("ขนาดที่แบบไม่ได้เขียนเป็นตัวเลข — ประมาณไว้: " + " · ".join(a["detail"] for a in est))
    if made:
        notes.append(f"แบบ {src} ที่นำเข้าไม่สมบูรณ์ — รายการต่อไปนี้{ADDED}: " + " · ".join(map(where, made)))
    if fixed:
        notes.append(f"แบบ {src} ที่นำเข้ามีส่วนที่วางผิด — {FIXED}: " +
                     " · ".join(f"{where(a)} ({a['detail']})" for a in fixed))
