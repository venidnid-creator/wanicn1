"""The owner's CSV of 30 Dec («E, Z, N» with no names, 256 points): columns read from the values, the «ใช้» tick
column, the outer pegs picked automatically, a known peg given as «E, N», and the working scale of the model."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])

# a 40 × 30 m lot at Bangkok-like UTM with 4 corners and 5 points inside, in the owner's E, Z, N order
ROWS = [(587600.0, 28.4, 1586600.0), (587640.0, 28.5, 1586600.0), (587640.0, 28.3, 1586630.0),
        (587600.0, 28.2, 1586630.0)] + [(587610.0 + 4 * k, 28.0, 1586610.0 + 3 * k) for k in range(5)]
TEXT = "\n".join(f"{e:.3f},{z:.3f},{n:.3f}" for e, z, n in ROWS)


def test_columns_read_from_values():
    from core import wanic_parcel as P
    pts = P.parse_csv(TEXT)
    assert pts[0] == ("หมุด 1", 587600.0, 1586600.0, 28.4)
    pts = P.parse_csv("\n".join(f"{i + 1},{n:.3f},{e:.3f},{z:.3f}" for i, (e, z, n) in enumerate(ROWS)))
    assert pts[1] == ("2", 587640.0, 1586600.0, 28.5)


def test_tick_hull_known_and_scale(tmp_path):
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_landdoc as LD
    p = SurveyPanel(None)
    f = tmp_path / "Csv1.csv"
    f.write_text(TEXT, encoding="utf-8")
    p.landdoc_csv(str(f), str(tmp_path / "m.pdf"))
    assert p.ld_tab.item(0, 3).text() == "28.400" and len(p.landdoc_pegs()) == 9
    on = p.landdoc_tick("hull")
    assert on == [0, 1, 2, 3] and [n for n, *_ in p.landdoc_pegs()] == ["หมุด 1", "หมุด 2", "หมุด 3", "หมุด 4"]
    assert "ใช้ 4 จาก 9 หมุด" in p.ld_count.text()
    p.ld_tab.item(5, 4).setCheckState(Qt.Checked)
    assert len(p.landdoc_pegs()) == 5
    p.landdoc_tick("hull")
    p.pa_k1.setText("587640.000,1586600.000")                     # «E, N» only — the peg with those values
    assert p._pa_known() == {"หมุด 2": (587640.0, 1586600.0)}
    r = p.parcel_run()
    assert abs(r["area"] - 1200.0) < 1e-6
    loc = LD.local(p.landdoc_pegs())
    assert LD.scale_for(loc) == 200 and abs(LD.size_at(1000) - 1.5) < 1e-9
    g = LD.groups(loc, scale=1000)
    assert g and LD.labels(loc, p.landdoc_pegs(), names=False, sides=False)[-1][3].startswith("เนื้อที่")
    p.landdoc_tick("none")
    assert p.landdoc_pegs() == []


def test_header_swapped_and_xlsx_rows():
    """CSV2_CL.xlsx (owner 30 Dec): header «P, N, E, Z» over eastings under N and northings under E."""
    from core import wanic_parcel as P
    rows = [["P", "N", "E", "Z", ""]] + [[str(i + 1), f"{e:.3f}", f"{n:.3f}", f"{z:.3f}", ""]
                                           for i, (e, z, n) in enumerate(ROWS)]
    pts = P.parse_csv(P.rows_to_text(rows))
    assert pts[0] == ("1", 587600.0, 1586600.0, 28.4) and P.SWAPPED


def test_survey_shots_are_not_a_parcel(tmp_path):
    """A road's shots (zig-zag across both edges, with levels) read as shots: nothing ticked, no parcel map, the
    message points to the road tab."""
    from core import wanic_parcel as P
    from plugins.wanic_survey import SurveyPanel
    shots = []
    for k in range(40):                                   # left edge, right edge, left … as a crew walks a road
        shots.append((587000.0 + (k % 2) * 8.0, 1586000.0 + 10.0 * k, 25.0 + 0.01 * k))
        shots.append((587004.0, 1586000.0 + 10.0 * k + 5.0, 25.1 + 0.01 * k))
    text = "\n".join(f"{e:.3f},{n:.3f},{z:.3f}" for e, n, z in shots)
    assert P.looks_topo(P.parse_csv(text))
    assert P.looks_topo(P.parse_csv(TEXT)) is None
    f = tmp_path / "road.csv"
    f.write_text(text, encoding="utf-8")
    p = SurveyPanel(None)
    assert p.landdoc_csv(str(f), str(tmp_path / "m.pdf")) is None
    assert p.landdoc_pegs() == [] and len(p.landdoc_rows(True)) == 80
    assert "จุดสำรวจภูมิประเทศ" in p.ld_out.toPlainText() and not (tmp_path / "m.pdf").exists()


def test_code_column_keeps_the_row():
    """CSV2.xlsx (owner 30 Dec): a 4th column «cl» on the centre-line shots — the rows are kept, not dropped."""
    from core import wanic_parcel as P
    text = "\n".join(f"{e:.3f},{n:.3f},{z:.3f}," + ("cl" if i in (2, 5) else "") for i, (e, z, n) in enumerate(ROWS))
    pts = P.parse_csv(text)
    assert len(pts) == len(ROWS) and pts[2][1:] == (587640.0, 1586630.0, 28.3)


def test_order_round_the_lot(tmp_path):
    """Owner 30 Dec «เรียงหมุดที่ติ๊กรอบแปลงอัตโนมัติ»: a table order that crosses itself is put right — by the
    pegs' numbers (a T lot), or by the lot's shape (an L lot with no numbers); the ▲ ▼ buttons move a row."""
    from core import wanic_parcel as P
    from plugins.wanic_survey import SurveyPanel
    T = [("หมุด 1", 0, 20), ("หมุด 5", 20, 20), ("หมุด 2", 10, 20), ("หมุด 8", 0, 30), ("หมุด 3", 10, 0),
         ("หมุด 7", 30, 30), ("หมุด 4", 20, 0), ("หมุด 6", 30, 20)]
    ring, how = P.order_ring_how(T)
    assert how == "ตามเลขหมุด" and P.crossings([(q[1], q[2]) for q in ring]) == 0
    assert abs(abs(P.signed_area([(q[1], q[2]) for q in ring])) - 500.0) < 1e-9
    L = [("A", 0, 0), ("C", 40, 10), ("F", 0, 30), ("E", 10, 30), ("D", 10, 10), ("B", 40, 0)]
    ring, how = P.order_ring_how(L)
    assert how == "ตามรูปแปลง" and abs(abs(P.signed_area([(q[1], q[2]) for q in ring])) - 600.0) < 1e-9
    ok = [("A", 0, 0), ("B", 40, 0), ("C", 40, 10)]
    assert P.order_ring_how(ok) == (ok, "ตามลำดับในตาราง")
    p = SurveyPanel(None)
    p.ld_fill([(n, 587000.0 + e, 1586000.0 + nn, 25.0) for n, e, nn in T])
    ring, how = p.landdoc_order()
    pegs = p.landdoc_pegs()
    assert how == "ตามเลขหมุด" and P.crossings([(e, n) for _m, e, n in pegs]) == 0
    assert p.ld_tab.item(0, 3).text() == "25.000" and "ตามเลขหมุด" in p.ld_out.toPlainText()
    p.ld_tab.setCurrentCell(0, 0)
    assert p.landdoc_move(1) == 1 and p.landdoc_pegs()[1][0] == pegs[0][0]
