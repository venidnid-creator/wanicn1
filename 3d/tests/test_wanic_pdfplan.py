"""Owner, 3 Dec: «สร้างการนำเข้าแบบแปลน pdf เมื่อนำเข้าแล้วให้สร้างเป็นโมเดล 3D … แยกเป็นชั้น ๆ»."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pymupdf = pytest.importorskip("pymupdf")

from core import wanic_building as B  # noqa: E402
from core import wanic_pdfplan as PP  # noqa: E402


def _foreign_plan(path, floors):
    """A plan PDF as another CAD program prints one: double-line walls (0.5 / 0.35 pt pens), door arcs, a window
    with its glass line, room names, «แปลนพื้นชั้น N» and «1:100» — one page a floor."""
    doc = pymupdf.open()
    k = 72 / 25.4 * 1000 / 100                      # points per metre at 1:100
    for n, rooms in enumerate(floors):
        pg = doc.new_page(width=1190, height=842)
        ox, oy = 150, 650

        def P(x, y):
            return pymupdf.Point(ox + x * k, oy - y * k)
        sh = pg.new_shape()
        t = 0.10
        segs = set()
        for x, y, w, d, _name in rooms:
            for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + d)), ((x, y + d), (x + w, y + d)),
                         ((x, y), (x, y + d))):
                segs.add((a, b))
        door = (2.0, 0.0, 0.9)
        window = (5.5, 0.0, 1.2)
        for (a, b) in segs:
            horiz = a[1] == b[1]
            for off in (-t / 2, t / 2):
                if horiz:
                    cuts = [(a[0], b[0])]
                    for cx, cy, w in (door, window):
                        if abs(cy - a[1]) < 1e-9 and a[0] < cx < b[0] and n == 0:
                            cuts = [(lo, hi) for lo, hi in cuts for lo, hi in ((lo, cx - w / 2), (cx + w / 2, hi))]
                    for lo, hi in cuts:
                        sh.draw_line(P(lo, a[1] + off), P(hi, a[1] + off))
                else:
                    sh.draw_line(P(a[0] + off, a[1]), P(a[0] + off, b[1]))
        sh.finish(width=0.5, color=(0, 0, 0))
        if n == 0:
            cx, cy, w = door                                   # the swing: a quarter circle hinged at the left jamb
            x0, kq = cx - w / 2, 0.5523
            sh.draw_bezier(P(x0 + w, cy), P(x0 + w, cy - kq * w), P(x0 + kq * w, cy - w), P(x0, cy - w))
            sh.draw_line(P(x0, cy), P(x0, cy - w))
            sh.finish(width=0.25, color=(0, 0, 0))
            cx, cy, w = window
            sh.draw_line(P(cx - w / 2, cy), P(cx + w / 2, cy))
            sh.finish(width=0.15, color=(0, 0, 0))
        sh.commit()
        for x, y, w, d, name in rooms:
            p = P(x + w / 2 - 0.5, y + d / 2)
            pg.insert_text(p, name, fontsize=9)
        pg.insert_text(pymupdf.Point(500, 780), f"FLOOR {n + 1} PLAN  1:100", fontsize=16)
    doc.save(path)


def test_a_plan_from_another_program_becomes_floors_rooms_and_openings(tmp_path):
    f1 = [(0, 0, 4.0, 4.0, "LIVING"), (4.0, 0, 3.5, 4.0, "BED"), (0, 4.0, 4.0, 3.0, "KITCHEN")]
    f2 = [(0, 0, 4.0, 4.0, "BED 2"), (4.0, 0, 3.5, 4.0, "BED 3")]
    path = str(tmp_path / "plan.pdf")
    _foreign_plan(path, [f1, f2])
    pages = PP.read(path)
    assert [p.floor for p in pages] == [0, 1]
    d = PP.to_building(pages, B.default_data())
    got = [sorted((r["name"], round(r["x"], 2), round(r["y"], 2), round(r["w"], 2), round(r["d"], 2))
                  for r in f["rooms"]) for f in d["floors"]]
    assert got[0] == sorted((n, x, y, w, dd) for x, y, w, dd, n in f1)
    assert got[1] == sorted((n, x, y, w, dd) for x, y, w, dd, n in f2)
    ops = sorted((o["type"], round(o["x"], 2), round(o["y"], 2), round(o["w"], 2)) for o in d["floors"][0]["openings"])
    assert ops == [("door", 2.0, 0.0, 0.9), ("window", 5.5, 0.0, 1.2)]
    # and from there the program's own: the model, the calculation, the BOQ
    E = B.elements(d)
    assert E["n"] == 2 and E["columns"] and E["beams"]
    from core import wanic_quantities as Q
    assert Q.compute(d)["lines"]


def test_a_scanned_page_says_it_cannot_be_read(tmp_path):
    doc = pymupdf.open()
    pg = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), 0)
    pix.clear_with(200)
    pg.insert_image(pg.rect, pixmap=pix)
    path = str(tmp_path / "scan.pdf")
    doc.save(path)
    p = PP.read_page(path, 0)
    assert not p.is_plan and p.notes
    with pytest.raises(ValueError):
        PP.to_building(PP.read(path))


def test_tracing_on_a_page_that_cannot_be_read(tmp_path):
    """A sheet whose lettering is outlines (or a scan): the grid typed from the drawing's dimension chain,
    grid 1-A clicked, rooms dragged roughly — they land on the grid exactly; calibration rescales them."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, PdfPlanDialog
    import tests.test_wanic_building as TB
    doc = pymupdf.open()
    pg = doc.new_page(width=1190, height=842)
    pg.draw_rect(pymupdf.Rect(200, 200, 600, 500), width=0.3)            # a few lines, no text
    path = str(tmp_path / "outlined.pdf")
    doc.save(path)
    panel = BuildingPanel(TB._App(Scene()))
    pages = PP.read(path)
    dlg = PdfPlanDialog(panel, path, pages)
    dlg.listw.setCurrentRow(0)
    p = dlg.page()
    k, H = dlg.k(p), dlg.view.H

    def pt(x, y):
        return (x / k, H - y / k)
    dlg.set_ref(pt(5.0, 3.0))
    dlg.grid_x.setText("3.50 3.00")
    dlg.grid_y.setText("4.00 2.20")

    def drag(x0, y0, x1, y1, name):
        dlg.room_name.setCurrentText(name)
        a = dlg.view.snapped(dlg.view.to_w(*pt(x0, y0)))
        b = dlg.view.snapped(dlg.view.to_w(*pt(x1, y1)))
        dlg.add_room(a, b)
    drag(5.13, 2.9, 8.38, 7.08, "ห้องนอน")                # a sloppy hand, ±12 cm
    drag(8.6, 3.1, 11.4, 6.9, "ห้องน้ำ")
    assert [(r["name"], r["w"], r["d"]) for r in p.rooms] == [("ห้องนอน", 3.5, 4.0), ("ห้องน้ำ", 3.0, 4.0)]
    dlg.open_w.setValue(0.8)
    dlg.add_opening(pt(8.5, 5.0), "door")
    assert p.openings and abs(p.openings[0]["x"] - 8.5) < 1e-6
    dlg.edit_at(pt(6.0, 4.0), ("ห้องนอนใหญ่", 3.5, 4.0))
    assert p.rooms[0]["name"] == "ห้องนอนใหญ่"
    d = PP.to_building(dlg.pages, B.default_data(), dlg.assign())
    assert sorted((r["name"], r["x"], r["y"], r["w"], r["d"]) for r in d["floors"][0]["rooms"]) == \
        sorted([("ห้องน้ำ", 3.5, 0.0, 3.0, 4.0), ("ห้องนอนใหญ่", 0.0, 0.0, 3.5, 4.0)])
    # a known dimension clicked: everything traced keeps its place on the paper at the new scale
    dlg.calibrate(pt(5.0, 3.0), pt(8.5, 3.0), metres=7.0)
    assert abs(p.scale - 200.0) < 1e-6 and p.rooms[0]["w"] == 7.0


def test_roof_to_piles_from_the_drawing():
    """Owner, 3 Dec «เพิ่มเติม ตั้งแต่หลังคา ถึง เสาเข็ม»: the values from the sections and schedules go into the
    building — the roof, the storey, the members and the piles — and the model follows them."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.0, d=4.0)]
    PP.apply_spec(d, {"roof": "gable", "pitch": 25.0, "overhang": 1.0, "tile": "R7", "floor_h": 3.2,
                      "floor_lift": 0.5, "slab_t": 0.12, "col": 0.25, "stump": 0.25, "b": "20×50",
                      "gb": "20×40", "rb": "15×30", "footing": "120×120×35", "footing_depth": 1.8,
                      "foundation": "pile", "piles": 3, "pile_b": 0.22, "pile_len": 12.0})
    s = B.settings_of(d)
    lib = B.library_of(d)
    assert (s["roof"], s["pitch"], s["overhang"], s["floor_h"]) == ("gable", 25.0, 1.0, 3.2)
    assert (lib["B1"]["b"], lib["B1"]["h"], lib["RB1"]["h"], lib["C1"]["b"]) == (0.2, 0.5, 0.3, 0.25)
    assert (lib["F1"]["w"], lib["F1"]["t"], lib["F1"]["piles"], lib["F1"]["pile_len"]) == (1.2, 0.35, 3, 12.0)
    assert B.foundation_mode(d) == "pile"
    E = B.elements(d)
    assert E["footings"] and E["H"] == 3.2


def test_fittings_and_electrical_points_placed_on_the_drawing(tmp_path):
    """Owner, 3 Dec (item 1): ไฟฟ้า สุขภัณฑ์ เฟอร์นิเจอร์ placed where the drawing's symbols are, then in the floor."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, PdfPlanDialog
    import tests.test_wanic_building as TB
    doc = pymupdf.open()
    doc.new_page(width=1190, height=842).draw_rect(pymupdf.Rect(200, 200, 600, 500), width=0.3)
    path = str(tmp_path / "p.pdf")
    doc.save(path)
    dlg = PdfPlanDialog(BuildingPanel(TB._App(Scene())), path, PP.read(path))
    dlg.listw.setCurrentRow(0)
    p = dlg.page()
    k, H = dlg.k(p), dlg.view.H

    def pt(x, y):
        return (x / k, H - y / k)
    dlg.set_ref(pt(5.0, 3.0))
    dlg.grid_x.setText("3.00")
    dlg.grid_y.setText("2.50")
    dlg.room_name.setCurrentText("ห้องน้ำ")
    dlg.add_room(dlg.view.snapped(dlg.view.to_w(*pt(5.0, 3.0))), dlg.view.snapped(dlg.view.to_w(*pt(8.0, 5.5))))
    dlg.add_fixture(pt(5.5, 5.2), "WC1")
    dlg.add_fixture(pt(7.6, 4.0), "LV")
    dlg.add_elec(pt(6.5, 4.2), "light")
    dlg.add_elec(pt(7.95, 3.4), "switch")
    assert len(p.fixtures) == 2 and p.fixtures[0]["dir"] == 0 and p.fixtures[1]["dir"] == 1
    dlg.remove_at(pt(7.6, 4.0))
    assert [f["type"] for f in p.fixtures] == ["WC1"]
    d = PP.to_building(dlg.pages, B.default_data(), dlg.assign())
    f0 = d["floors"][0]
    assert f0["fixtures"][0]["type"] == "WC1" and abs(f0["fixtures"][0]["x"] - 0.5) < 1e-6
    assert sorted(e["type"] for e in f0["elec"]) == ["light", "switch"]
    from core import wanic_mep as M
    rec = M.plan(d)[0]
    assert rec["lights"] == 1 and rec["switches"] == 1


def test_a_five_storey_set_comes_back_floor_by_floor(tmp_path):
    """Owner, 3 Dec «การนำ pdf เข้ามาแล้วขึ้น 3d ให้รองรับอาคารได้หลายชั้น»: every floor plan of a five-storey set
    (the top two smaller) read back to its own floor, rooms and openings as drawn; a stair placed per floor."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_drawings as D
    from plugins.wanic_building import render_pdf
    d = B.default_data()
    base = [dict(name="ห้องโถง", x=0, y=0, w=4.0, d=4.0), dict(name="ห้องนอน", x=4.0, y=0, w=4.0, d=4.0),
            dict(name="ห้องน้ำ", x=8.0, y=0, w=2.0, d=2.5), dict(name="ห้องเก็บของ", x=0, y=4.0, w=4.0, d=3.0)]
    d["floors"] = []
    for k in range(5):
        f = B.new_floor()
        f["rooms"] = [dict(r, id=f"r{k}{i}", name=f"{r['name']} {k + 1}") for i, r in enumerate(base if k < 3 else base[:2])]
        f["openings"] = [dict(id=f"o{k}", type="door", style="D2", x=4.0, y=2.0, w=0.8, h=2.0)]
        d["floors"].append(f)
    path = str(tmp_path / "five.pdf")
    render_pdf([s for s in D.build_set(d, {"project": "x"}, ("A",)) if s.title.startswith("แปลนพื้น")], path)
    pages = PP.read(path)
    assert [p.floor for p in pages] == [0, 1, 2, 3, 4]
    for p in pages[:4]:
        p.stairs.append({"x": 2.0 + p.rooms[0]["x"], "y": 5.5 + p.rooms[0]["y"], "dir": 0, "w": 1.0,
                         "type": "straight"})
    got = PP.to_building(pages, B.default_data())
    assert len(got["floors"]) == 5
    for f, g in zip(d["floors"], got["floors"]):
        assert sorted((r["name"], r["x"], r["y"], r["w"], r["d"]) for r in f["rooms"]) == \
            sorted((r["name"], round(r["x"], 2), round(r["y"], 2), round(r["w"], 2), round(r["d"], 2)) for r in g["rooms"])
        assert [(o["type"], round(o["x"], 2), round(o["y"], 2)) for o in g["openings"]] == [("door", 4.0, 2.0)]
    E = B.elements(got)
    assert E["n"] == 5 and len({e["floor"] for e in E["stairs"]}) == 4


def test_one_symbol_placed_finds_its_copies_on_every_floor(tmp_path):
    """Owner, 3 Dec, item 2 «อ่านสัญลักษณ์อัตโนมัติ»: a lamp symbol (a circle with a cross) placed once is found
    wherever the drawing repeats it, on every page chosen as a floor, and turned copies too."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, PdfPlanDialog
    import tests.test_wanic_building as TB
    doc = pymupdf.open()
    spots = [[(300, 300), (420, 300), (300, 420)], [(350, 350), (500, 360)]]
    for page_spots in spots:
        pg = doc.new_page(width=1190, height=842)
        sh = pg.new_shape()
        sh.draw_rect(pymupdf.Rect(200, 200, 700, 600))
        for (x, y) in page_spots:                        # the lamp block: a circle, a cross, a tick
            sh.draw_circle(pymupdf.Point(x, y), 5)
            sh.draw_line(pymupdf.Point(x - 5, y), pymupdf.Point(x + 5, y))
            sh.draw_line(pymupdf.Point(x, y - 5), pymupdf.Point(x, y + 5))
            sh.draw_line(pymupdf.Point(x + 5, y), pymupdf.Point(x + 8, y + 3))
        sh.draw_circle(pymupdf.Point(600, 500), 9)       # another symbol: not a lamp
        sh.finish(width=0.3)
        sh.commit()
    path = str(tmp_path / "lamps.pdf")
    doc.save(path)
    dlg = PdfPlanDialog(BuildingPanel(TB._App(Scene())), path, PP.read(path))
    for p, fl in zip(dlg.pages, (0, 1)):
        p.floor = fl
    dlg.listw.setCurrentRow(0)
    dlg.add_elec((300.0, 300.0), "light", like=True)
    assert len(dlg.pages[0].elec) == 3 and len(dlg.pages[1].elec) == 2
    assert all(e["type"] == "light" for p in dlg.pages for e in p.elec)


def test_runs_traced_on_a_systems_sheet_replace_the_automatic_ones(tmp_path):
    """Owner, 3 Dec, item 3: the pipe and conduit runs traced on the SN/EE sheet of a floor (its own page, lined up
    through grid 1-A) — measured into the BOQ and drawn in the model in place of the program's own routes."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from core import wanic_mep as M, wanic_quantities as Q
    from plugins.wanic_building import BuildingPanel, PdfPlanDialog
    import tests.test_wanic_building as TB
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page(width=1190, height=842).draw_rect(pymupdf.Rect(200, 200, 600, 500), width=0.3)
    path = str(tmp_path / "plan_and_sn.pdf")
    doc.save(path)
    dlg = PdfPlanDialog(BuildingPanel(TB._App(Scene())), path, PP.read(path))
    dlg.listw.setCurrentRow(0)
    p0 = dlg.page()
    k, H = dlg.k(p0), dlg.view.H

    def pt(x, y):
        return (x / k, H - y / k)
    dlg.set_ref(pt(5.0, 3.0))
    dlg.grid_x.setText("3.00")
    dlg.grid_y.setText("2.50")
    dlg.room_name.setCurrentText("ห้องน้ำ")
    dlg.add_room(dlg.view.snapped(dlg.view.to_w(*pt(5.0, 3.0))), dlg.view.snapped(dlg.view.to_w(*pt(8.0, 5.5))))
    dlg.add_fixture(pt(5.5, 5.2), "WC1", like=False)
    # the SN sheet: the same floor, its ⊕ on grid 1-A two metres further right on the paper
    dlg.listw.setCurrentRow(1)
    p1 = dlg.page()
    p1.floor = 0
    dlg.set_ref(pt(7.0, 3.0))
    dlg.run_kind.setCurrentIndex(dlg.run_kind.findData("supply"))
    for q in ((7.2, 3.2), (10.0, 3.2), (10.0, 5.0)):
        dlg.run_point(pt(*q))
    assert dlg.run_end() and p1.runs[0]["pts"] == [[7.2, 3.2], [10.0, 3.2], [10.0, 5.0]]
    d = PP.to_building(dlg.pages, B.default_data(), dlg.assign())
    f0 = d["floors"][0]
    assert len(f0["rooms"]) == 1 and f0["runs"][0]["pts"] == [[0.2, 0.2], [3.0, 0.2], [3.0, 2.0]]
    kinds = [k_ for _g, k_ in M.members(d)]
    assert "run_supply" in kinds and "pipe_supply" not in kinds
    line = next(ln for ln in Q.compute(d)["lines"] if ln["desc"].startswith("ท่อประปา PVC"))
    assert "วัดแนวท่อตามแบบ 4.60" in line["basis"]


def test_auto_pick_takes_the_floor_plans_not_the_details():
    """ถ้าอ่านไม่ครบ 3D จะไม่ตรงแบบ (owner, 3 Dec): with no floor names on the sheets, the first run of pages
    that look like floor plans are the floors; a door schedule, details and later structural plans are not."""
    from core import wanic_pdfplan as PP

    def page(i, rooms):
        return PP.Page(i, title=str(i), rooms=[{"name": "ห้อง", "x": 4.0 * k, "y": 0.0, "w": w, "d": d}
                                               for k, (w, d) in enumerate(rooms)])
    house = [(4, 4), (3, 4), (3, 3), (2, 3), (4, 3), (1.2, 2)]
    pages = [page(0, [(1, 1)] * 3), page(3, [(0.8, 1.2)] * 12), page(10, house), page(11, house[:5]),
             page(14, [(1, 2.5)] * 4), page(30, [(1, 1.5)] * 30), page(36, house)]
    got = PP.auto_pick(pages)
    assert got == {10: 0, 11: 1}
    assert not PP.plan_like(pages[1]) and PP.plan_like(pages[2])


def test_a_plan_read_at_the_wrong_scale_is_read_again_at_the_title_blocks(tmp_path):
    """ข6 (owner 3 Dec): the title block (OCR) says another scale than the one the rooms were read at —
    the page is read again, the rooms come out at their true size, the floor kept."""
    f1 = [(0, 0, 4.0, 4.0, "LIVING"), (4.0, 0, 3.5, 4.0, "BED"), (0, 4.0, 4.0, 3.0, "KITCHEN")]
    path = str(tmp_path / "plan.pdf")
    _foreign_plan(path, [f1])
    p = PP.read_page(path, 0, 200.0)
    p.floor = 0
    assert max(r["w"] for r in p.rooms) > 7.5                     # twice the size at the wrong scale
    q = PP.reread(path, p, 100.0)
    assert q.floor == 0 and q.scale == 100.0
    assert sorted(round(r["w"], 2) for r in q.rooms) == [3.5, 4.0, 4.0]
    r = PP.rescale(PP.read_page(path, 0, 200.0), 100.0)          # a traced page: scaled instead
    assert sorted(round(x["w"], 1) for x in r.rooms) == [3.5, 4.0, 4.0]


def test_ok_reads_the_values_and_rereads_a_plan_at_its_title_scale(tmp_path, monkeypatch):
    """ข3 + ข6 (owner 3 Dec): OK without «อ่านค่าจากแบบ» reads the values once; the plan whose title block
    gives another scale is read again at it before the building is made."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    monkeypatch.setenv("WANIC_SPEC_AUTO", "1")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_spec_read as SR
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, PdfPlanDialog
    import tests.test_wanic_building as TB
    f1 = [(0, 0, 4.0, 4.0, "LIVING"), (4.0, 0, 3.5, 4.0, "BED"), (0, 4.0, 4.0, 3.0, "KITCHEN")]
    path = str(tmp_path / "plan.pdf")
    _foreign_plan(path, [f1])
    p = PP.read_page(path, 0, 200.0)                     # read at the wrong scale
    p.floor = 0
    calls = []

    def fake(path_, pages, progress=None, ocr=None):
        calls.append(1)
        pages[0].scale = 100.0                           # what the title block says
        return {"pile_len": {"value": 6.0, "page": 34, "text": "6.00"}}
    monkeypatch.setattr(SR, "read", fake)
    dlg = PdfPlanDialog(BuildingPanel(TB._App(Scene())), path, [p])
    dlg.pages[0].floor = 0                               # picked as floor 1 in the sheet tab
    dlg.accept()
    assert calls == [1]
    q = dlg.pages[0]
    assert q.floor == 0 and q.scale == 100.0
    assert sorted(round(r["w"], 2) for r in q.rooms) == [3.5, 4.0, 4.0]
    assert dlg.spec_values()["pile_len"] == 6.0
    dlg.accept()
    assert calls == [1]                                  # once only


def test_rooms_from_the_painted_spaces_snap_to_the_wall_and_column_lines():
    """ข5 (owner 3 Dec «ขนาดห้องตรงแบบ»): the raster finds a room from wall face to wall face on a 5 cm grid —
    its edges go to the wall centre / column lines, neighbours meet, the size is column to column."""
    p = PP.Page(0)
    p.columns = [(0.0, 0.0, 0.2), (4.0, 0.0, 0.2), (7.5, 0.0, 0.2), (0.0, 4.0, 0.2), (4.0, 4.0, 0.2), (7.5, 4.0, 0.2)]
    p.walls = [PP.Wall("y", 4.0, 0.0, 4.0, 0.1)]
    p.rooms = [{"name": "A", "x": 0.05, "y": 0.10, "w": 3.90, "d": 3.85},
               {"name": "B", "x": 4.10, "y": 0.05, "w": 3.35, "d": 3.90}]
    assert PP.snap_rooms(p) == 8
    assert [(r["x"], r["y"], r["w"], r["d"]) for r in p.rooms] == [(0.0, 0.0, 4.0, 4.0), (4.0, 0.0, 3.5, 4.0)]


def test_rooms_without_a_name_take_the_thai_written_in_them(monkeypatch):
    """ข2 (owner 3 Dec «อ่านภาษาไทย»): what the Thai OCR read, put right against the room names, names the
    rooms still called «ห้อง» — inside first, then a name just over a wall."""
    assert PP.thai_word("ฑานอาหาร") == "ทานอาหาร" and PP.thai_word("ห้องน้า") == "ห้องน้ำ"
    assert PP.thai_word("ดูแบบขยาย") == "" and PP.thai_word("1:100") == ""
    import pymupdf
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "t.pdf")
    doc = pymupdf.open()
    doc.new_page(width=1000, height=700)
    doc.save(path)
    p = PP.Page(0)
    p.rooms = [{"name": "ห้อง", "x": 0.0, "y": 0.0, "w": 4.0, "d": 4.0},
               {"name": "ห้อง", "x": 4.0, "y": 0.0, "w": 1.2, "d": 2.0},
               {"name": "LIVING", "x": 0.0, "y": 4.0, "w": 4.0, "d": 3.0}]
    k = PP.PT_M * p.scale

    def at(x, y, t):                                     # a line centred on building (x, y) m
        px, py = x / k, 700 - y / k
        return (px - 10, py - 4, px + 10, py + 4, t, 90.0)
    lines = [at(2.0, 2.0, "ห้องนอน"), at(5.6, 1.0, "ห้องน้า"), at(2.0, 5.5, "ครัว"), at(2.0, 1.0, "ดูแบบขยาย")]
    assert PP.name_rooms_thai(path, p, lines) == 2
    assert [r["name"] for r in p.rooms] == ["ห้องนอน", "ห้องน้ำ", "LIVING"]


def test_the_sheet_number_is_the_title_block_one_not_a_detail_callout():
    """Item 21 (24 Dec): the program's own A-04 plan carries callouts «A-10» «A-17» «A-19» on the left; the
    sheet's own number sits in the title block at the right — and its title «แปลนพืนชัน 1» lost the tone marks."""
    p = PP.Page(index=5, title="แปลนพืนชัน 1",
                texts=[(9.1, 13.0, "A-10"), (25.4, 13.0, "A-17"), (20.4, 13.8, "A-19"), (36.6, 4.2, "A-04")])
    assert PP.sheet_code(p) == "A-04"
    assert PP._floor_of("แปลนพืนชัน 1") == 0 and PP._floor_of("แปลนพื้นชั้น 2") == 1
