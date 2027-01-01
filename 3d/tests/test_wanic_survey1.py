"""งานสำรวจ 1 (owner 30 Dec: the vocational course book, รหัส 2106-2106) — the program's answers against the book's
worked examples, and the points → DXF with contours of Contour.pdf (step 3, without another program)."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])


def test_book_examples():
    from core import wanic_survey1 as V
    assert V.rf(1, 100) == 10000 and V.ground_m(5, 500) == 25 and V.rf(7, 140) == 2000     # ตัวอย่าง 1–3
    assert V.ground_m(8, 50000) == 4000 and abs(V.rescale_cm(28.5, 4000, 20000) - 5.7) < 1e-9   # 4, 6
    assert round(V.tape_true(278.520, 49.950, 50), 3) == 278.241                                # p. 55
    r = V.precision(273.805, 273.682)
    assert r["approx"] == 273 and r["ratio"] == 2219 and r["grade"] is None                       # p. 56, < 1:3,000
    assert (V.bearing(60), V.bearing(135), V.bearing(210)) == ("N60°E", "S45°E", "S30°W")         # p. 97
    assert V.azimuth("S", 30, "W") == 210 and V.back_azimuth(310) == 130                           # p. 98
    assert V.angle_at(140, 55) == 85 and V.angle_at(60, 320) == 100                                # p. 100–101
    assert [V.next_azimuth(150, 115), V.next_azimuth(85, 140), V.next_azimuth(45, 110)] == [85, 45, 335]
    assert round(V.obstacle(50, 35.50)["BD"], 3) == 45.638                                         # p. 167–168
    e, n = V.offset_point((0, 0), (0, 10), 5.0, 2.0)
    assert abs(e - 2.0) < 1e-9 and abs(n - 5.0) < 1e-9


def test_tab_and_points_dxf(tmp_path):
    import ezdxf
    from core import wanic_survey1 as V
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel(None)
    o = "\n".join(p.survey1())
    assert "278.241" in o and "1 : 2,219" in o and "45.638" in o and "335°" in o
    lines = o.splitlines()
    assert all("ที่มา" in ln for i, ln in enumerate(lines) if i != 2)   # owner 30 Dec: every figure names its source
    assert "ไม่ได้ให้ค่า" in lines[2]                              # no α of our own: the tape's maker gives it
    p.s1["temp"].setText("278.520, 35, 20, 0.0000116")
    assert "+0.0485" in p.survey1()[2]
    pts = [(str(i), 1000.0 + 5 * (i // 6), 2000.0 + 5 * (i % 6), 19.0 + 0.1 * (i % 6) + 0.05 * (i // 6))
           for i in range(36)]
    txt, info = V.points_dxf(pts, 0.25)
    d = ezdxf.read(io.StringIO(txt))
    lay = {e.dxf.layer for e in d.modelspace()}
    assert {"POINTS", "PT_NAME", "PT_LEVEL", "CONTOUR"} <= lay and info["points"] == 36 and info["contours"] > 0
    assert all(19.0 <= lv <= 19.0 + 0.5 + 0.25 + 1e-9 for lv in info["levels"])
    p.p_in.setPlainText("\n".join(",".join(map(str, q)) for q in pts))
    p.p_bm.setText("0")
    p.p_rl.setValue(101.0)
    path, info = p.points_dxf(str(tmp_path / "c.dxf"))
    assert (tmp_path / "c.dxf").exists() and min(info["levels"]) > 100.9


def test_three_points_give_both_contours_each_labelled():
    """Owner 1 Jan «มีเส้นเดียว ถูกหรือไม่»: 3 points 101.073–101.593 m at 0.25 m → 101.25 and 101.50, the second
    short by the high point; with no 1.00 m level in the range every line now carries its level."""
    from core import wanic_survey1 as S1
    txt, info = S1.points_dxf([("12", 20, 10, 101.261), ("2", 12, 5, 101.073), ("1", 2, 3, 101.593)])
    assert info["levels"] == [101.25, 101.5] and info["contours"] == 2
    assert "\n101.25\n" in txt and "\n101.50\n" in txt
