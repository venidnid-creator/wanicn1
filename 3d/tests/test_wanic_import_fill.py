"""Owner, 3 Dec: an imported .pdf/.dxf/.dwg that leaves parts out — the program makes them, tells the user what
was missing, and the take-off notes say «สร้างเพิ่มเติม ไม่มีในต้นฉบับ»; every tool works on the result."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B  # noqa: E402
from core import wanic_import_fill as IF  # noqa: E402


def _floor(names, doors=(), windows=()):
    f = B.new_floor()
    f["rooms"] = [{"id": f"r{i}", "name": n, "x": 4.0 * i, "y": 0.0, "w": 4.0, "d": 4.0} for i, n in enumerate(names)]
    for x, y in doors:
        f["openings"].append({"id": f"d{x}", "type": "door", "style": "D1", "x": x, "y": y, "w": 0.9, "h": 2.0})
    for x, y in windows:
        f["openings"].append({"id": f"w{x}", "type": "window", "style": "W1", "x": x, "y": y, "w": 1.2, "h": 1.1})
    return f


def _doors_of(f, r):
    return [o for o in f["openings"] if o["type"] == "door" and IF._on_edge(r, o)]


def test_rooms_without_doors_or_windows_get_them_and_a_way_in():
    d = B.default_data()
    d["floors"] = [_floor(["ห้องนั่งเล่น", "ห้องนอน", "ห้องน้ำ"])]
    added = IF.complete(d, pages=[], roof_found=True)
    f = d["floors"][0]
    for r in f["rooms"]:
        assert _doors_of(f, r), r["name"]
    assert any(a["what"] == "ประตูทางเข้าหลัก" for a in added)
    assert any(IF._front_door(f, o) for o in f["openings"] if o["type"] == "door")
    wins = [o for o in f["openings"] if o["type"] == "window"]
    assert len(wins) == 3 and min(o["w"] for o in wins) == 0.6          # the bathroom's vent window
    assert all(o.get("src") == "added" for o in f["openings"])
    # the WC opens to a dry room, never through another wet one
    wc = f["rooms"][2]
    assert _doors_of(f, wc)[0]["w"] == 0.7


def test_a_complete_drawing_gets_nothing_added_for_doors_and_windows():
    d = B.default_data()
    d["floors"] = [_floor(["ห้องนั่งเล่น", "ห้องนอน"], doors=[(2.0, 0.0), (4.0, 2.0)],
                          windows=[(6.0, 0.0), (2.0, 4.0)])]
    added = IF.complete(d, pages=[], roof_found=True)
    assert not [a for a in added if a["kind"] in ("door", "window")]


def test_a_missing_middle_floor_and_the_stair_are_made():
    d = B.default_data()
    d["floors"] = [_floor(["ห้องนั่งเล่น", "ห้องครัว"], doors=[(2.0, 0.0), (4.0, 2.0)], windows=[(6.0, 0.0), (2.0, 4.0)]),
                   B.new_floor(),
                   _floor(["ห้องนอน", "ห้องนอน 2"], doors=[(4.0, 2.0)], windows=[(6.0, 0.0), (2.0, 4.0)])]
    added = IF.complete(d, pages=[], roof_found=False)
    kinds = {a["kind"] for a in added}
    assert {"floor", "stair", "roof", "structure", "elec"} <= kinds
    assert len(d["floors"][1]["rooms"]) == 2
    assert d["floors"][0]["stairs"] and d["floors"][1]["stairs"]
    E = B.elements(d)                                  # the model builds on the completed building
    assert len(E["floors"]) == 3


def test_take_off_notes_say_added_not_in_the_original():
    from core import wanic_quantities as Q
    d = B.default_data()
    d["floors"] = [_floor(["ห้องนั่งเล่น", "ห้องนอน", "ห้องน้ำ"])]
    IF.complete(d, pages=[], roof_found=False, source="DXF")
    r = Q.compute(d)
    assert any(IF.ADDED in n and "DXF" in n for n in r["notes"])
    tagged = [ln for ln in r["lines"] if IF.ADDED in (ln.get("note") or "")]
    assert any(ln.get("cat") == 8 for ln in tagged)    # the doors and windows
    assert any(ln.get("cat") == 7 for ln in tagged)    # the roof the drawing had no plan of
    msg = IF.report(d["drawing_info"]["import_added"], "DXF")
    assert msg.startswith("ไฟล์ DXF ที่นำเข้ายังไม่สมบูรณ์") and IF.ADDED in msg


def test_wrongly_placed_openings_are_corrected_and_said_so():
    """Owner, 3 Dec «สิ่งที่ยังไม่ได้ทำ ให้แก้ไข และทำได้เลย โดยแจ้งในหมายเหตุว่า ได้แก้ไขให้แล้ว»."""
    d = B.default_data()
    g = _floor(["ห้องนั่งเล่น", "ห้องครัว"], doors=[(2.0, 0.0), (4.0, 2.0)], windows=[(6.0, 0.0)])
    up = _floor(["ห้องนอน", "ห้องนอน 2"], doors=[(4.0, 2.0)])
    up["openings"] += [
        {"id": "a", "type": "door", "style": "D1", "x": 2.0, "y": 0.0, "w": 0.9, "h": 2.0},     # to the open air
        {"id": "b", "type": "window", "style": "W1", "x": 6.0, "y": 0.3, "w": 1.2, "h": 1.1},   # 0.30 off the wall
        {"id": "c", "type": "window", "style": "W1", "x": 20.0, "y": 9.0, "w": 1.2, "h": 1.1},  # nowhere
        {"id": "e", "type": "window", "style": "W1", "x": 6.3, "y": 0.0, "w": 1.2, "h": 1.1},   # on top of b
        {"id": "f", "type": "window", "style": "W1", "x": 0.0, "y": 3.9, "w": 1.2, "h": 1.1},   # past the corner
    ]
    d["floors"] = [g, up]
    added = IF.complete(d, pages=[], roof_found=True)
    fixes = [a for a in added if a["kind"] == "fix"]
    text = " ".join(a["detail"] for a in fixes)
    for said in ("เปลี่ยนเป็นหน้าต่าง", "ย้ายเข้าแนวผนัง", "ตัดออกให้แล้ว", "ซ้อนทับ", "เลื่อนเข้ามา"):
        assert said in text, said
    ids = {o["id"]: o for o in up["openings"]}
    assert ids["a"]["type"] == "window" and ids["a"]["src"] == "fixed"
    assert ids["b"]["y"] == 0.0 and "c" not in ids and "e" not in ids
    assert ids["f"]["y"] <= 4.0 - 0.1 - 0.6 + 1e-6
    msg = IF.report(added)
    assert IF.FIXED.split(" (")[0] in msg and "【ส่วนที่วางผิด" in msg
    from core import wanic_quantities as Q
    r = Q.compute(d)
    assert any(IF.FIXED in n for n in r["notes"])
    assert any(IF.FIXED in (ln.get("note") or "") for ln in r["lines"])


def test_a_correct_drawing_is_not_corrected():
    d = B.default_data()
    d["floors"] = [_floor(["ห้องนั่งเล่น", "ห้องนอน"], doors=[(2.0, 0.0), (4.0, 2.0)], windows=[(6.0, 0.0), (2.0, 4.0)])]
    assert not [a for a in IF.complete(d, pages=[], roof_found=True) if a["kind"] == "fix"]
