"""Owner, 3 Dec: «เพิ่มเติมการนำเข้า pdf ให้นำเข้าไฟล์ DXF , DWG ได้ด้วย» — «ให้ขึ้น 3D ได้»."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pymupdf = pytest.importorskip("pymupdf")
ezdxf = pytest.importorskip("ezdxf")

from core import wanic_building as B  # noqa: E402
from core import wanic_cadplan as CP  # noqa: E402
from core import wanic_pdfplan as PP  # noqa: E402

FLOORS = [
    [(0, 0, 4, 4, "ห้องนอน"), (4, 0, 4, 4, "ห้องนั่งเล่น")],
    [(0, 0, 4, 4, "ห้องนอน 2"), (4, 0, 4, 4, "ห้องพระ")],
]


def _cad_plan(path, units=4, scale=1000.0, frame=True):
    """A model space as an office draws it: two floor plans side by side (millimetres), walls as double lines
    on «A-WALL» with no lineweight set, a door with its swing arc, a window, room names, «แปลนพื้นชั้น N»
    titles, a dimension, a WC block and a sheet frame round it all."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = units
    for name, lt in (("A-WALL", "CONTINUOUS"), ("A-DOOR", "CONTINUOUS"), ("A-WIN", "CONTINUOUS"),
                     ("A-TEXT", "CONTINUOUS"), ("FRAME", "CONTINUOUS"), ("GRID", "CENTER"), ("SANI", "CONTINUOUS")):
        doc.layers.add(name, linetype=lt)
    wc = doc.blocks.new("WC")
    wc.add_lwpolyline([(-200, 0), (200, 0), (200, 250), (-200, 250)], close=True)
    wc.add_ellipse((0, 450), major_axis=(0, 220), ratio=0.7)
    msp = doc.modelspace()
    t = 0.10
    for n, rooms in enumerate(FLOORS):
        ox = n * 20.0                                      # the second plan 20 m to the right

        def L(a, b, layer="A-WALL"):
            msp.add_line(((ox + a[0]) * scale, a[1] * scale), ((ox + b[0]) * scale, b[1] * scale),
                         dxfattribs={"layer": layer})
        segs = set()
        for x, y, w, d, _nm in rooms:
            for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + d)), ((x, y + d), (x + w, y + d)),
                         ((x, y), (x, y + d))):
                segs.add((a, b))
        door, window = (2.0, 0.0, 0.9), (5.5, 0.0, 1.2)
        for a, b in segs:
            for off in (-t / 2, t / 2):
                if a[1] == b[1]:
                    cuts = [(a[0], b[0])]
                    for cx, cy, w in (door, window):
                        if abs(cy - a[1]) < 1e-9 and a[0] < cx < b[0]:
                            cuts = [(lo, hi) for lo, hi in cuts for lo, hi in ((lo, cx - w / 2), (cx + w / 2, hi))]
                    for lo, hi in cuts:
                        L((lo, a[1] + off), (hi, a[1] + off))
                else:
                    L((a[0] + off, a[1]), (a[0] + off, b[1]))
        cx, cy, w = door
        x0 = cx - w / 2
        msp.add_arc(((ox + x0) * scale, cy * scale), w * scale, 270, 360, dxfattribs={"layer": "A-DOOR"})
        L((x0, cy), (x0, cy - w), "A-DOOR")
        cx, cy, w = window
        L((cx - w / 2, cy), (cx + w / 2, cy), "A-WIN")
        for x, y, w_, d, nm in rooms:
            msp.add_text(nm, height=200, dxfattribs={"layer": "A-TEXT"}).set_placement(
                ((ox + x + w_ / 2 - 0.5) * scale, (y + d / 2) * scale))
        msp.add_text(f"แปลนพื้นชั้น {n + 1}", height=400, dxfattribs={"layer": "A-TEXT"}).set_placement(
            ((ox + 1.0) * scale, -2.5 * scale))
        msp.add_line(((ox - 1.5) * scale, 2 * scale), ((ox + 9.5) * scale, 2 * scale), dxfattribs={"layer": "GRID"})
        msp.add_blockref("WC", ((ox + 1.0) * scale, 2.5 * scale), dxfattribs={"layer": "SANI"})
        msp.add_linear_dim(base=((ox) * scale, 5 * scale), p1=(ox * scale, 4 * scale),
                           p2=((ox + 8) * scale, 4 * scale)).render()
    if frame:
        msp.add_lwpolyline([(-5 * scale, -5 * scale), (35 * scale, -5 * scale), (35 * scale, 25 * scale),
                            (-5 * scale, 25 * scale)], close=True, dxfattribs={"layer": "FRAME"})
        msp.add_lwpolyline([(-6 * scale, -6 * scale), (80 * scale, -6 * scale)], dxfattribs={"layer": "FRAME"})
    doc.saveas(path)
    return path


def test_dxf_plans_become_pages_at_the_exact_scale(tmp_path):
    dxf = _cad_plan(str(tmp_path / "บ้าน.dxf"))
    pdf, S, um, n = CP.to_pdf(dxf, str(tmp_path / "out.pdf"))
    assert (S, um, n) == (100.0, 0.001, 2)                 # one page a plan, the frame joined nothing
    pages = PP.read(pdf, scale=S)
    assert [p.floor for p in pages] == [0, 1]
    assert "แปลนพื้นชั้น 1" in pages[0].title


def test_dxf_reads_rooms_doors_windows_and_builds_the_3d_model(tmp_path):
    dxf = _cad_plan(str(tmp_path / "plan.dxf"))
    _pdf, pages = CP.read(dxf)
    assert all(getattr(p, "calibrated", False) for p in pages)
    p0, p1 = pages
    names = sorted(r["name"] for r in p0.rooms)
    assert names == sorted(["ห้องนอน", "ห้องนั่งเล่น"])
    for r in p0.rooms:
        assert r["w"] == pytest.approx(4.0, abs=0.06) and r["d"] == pytest.approx(4.0, abs=0.06)
    types = sorted(o["type"] for o in p0.openings)
    assert "door" in types and "window" in types
    assert sorted(r["name"] for r in p1.rooms) == sorted(["ห้องนอน 2", "ห้องพระ"])
    d = PP.to_building(pages)
    assert len(d["floors"]) == 2
    E = B.elements(d)                                      # the model builds: structure, BOQ follow
    assert len(E["floors"]) == 2 and E["floors"][1]["rooms"]


def test_unitless_metres_file_is_judged_by_its_size(tmp_path):
    dxf = _cad_plan(str(tmp_path / "m.dxf"), units=0, scale=1.0, frame=False)
    _pdf, S, um, n = CP.to_pdf(dxf, str(tmp_path / "m.pdf"))
    assert um == 1.0 and n == 2 and S == 100.0


def test_bad_file_is_a_clear_error(tmp_path):
    bad = tmp_path / "x.dxf"
    bad.write_text("not a dxf")
    with pytest.raises(Exception):
        CP.to_pdf(str(bad))


def test_dwg_goes_through_the_converter():
    dwg = Path(__file__).resolve().parents[2] / "cad" / "tests" / "data" / "angular_2l_oda.dwg"
    from formats import dwg_bridge
    if not dwg.is_file() or not dwg_bridge.have_dwg_support():
        pytest.skip("no DWG sample or converter here")
    _pdf, S, _um, n = CP.to_pdf(str(dwg))
    assert n >= 1 and S > 0


def test_text_as_windows_fonts_give_it_back_reads_right():
    """Windows run 47066470610: Tahoma's text came back with a no-break space and «น้ำ» as ํ + a control + า."""
    assert PP.clean("แปลนพื้นชั้น\xa01") == "แปลนพื้นชั้น 1"
    assert PP.clean("ห้องนํ\x0bา 1") == "ห้องน้ำ 1"
    assert PP.clean("ห้องนอน\xa02") == "ห้องนอน 2"
    assert PP.clean("ห้องน้ำ") == "ห้องน้ำ"
