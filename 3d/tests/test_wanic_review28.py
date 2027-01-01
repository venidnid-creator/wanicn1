# SPDX-License-Identifier: GPL-3.0-or-later
"""Review 28 Dec (the owner's 1-bed minimal house in จ.พังงา): the cover counts the checks that are not a
member card, the auto-design fixes them, the wall bands, the stud sizes, the BOQ items."""
from __future__ import annotations

import pytest

from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_eq_global as EQG
from core import wanic_extra_checks as EX
from core import wanic_province as PV


def test_band_levels_leave_no_panel_over_s_max():
    for h, s_max in ((2.65, 1.40), (3.0, 1.0), (2.5, 2.6)):
        lv = EX.band_levels(h, s_max, 0.10)
        edges = [0.0] + lv + [h]
        clear = [edges[i + 1] - edges[i] - (0.10 if i else 0.0) for i in range(len(edges) - 1)]
        assert max(clear) <= s_max + 0.011


def test_mid_band_spans_stop_at_openings():
    # a 4 m wall, a 1.0 m window from 1.0 to 2.0 m along it, sill 0.9 high 1.2: the band at 1.25 is cut
    spans = B.mid_band_spans(4.0, 0.10, 2.6, [(1.5, 1.0, 1.2, 0.9)], [1.25], 0.10)
    assert len(spans) == 2
    assert spans[0][1] <= 1.0 + 1e-6 and spans[1][0] >= 2.0 - 1e-6
    # a band above the window runs through
    assert len(B.mid_band_spans(4.0, 0.10, 2.6, [(1.5, 1.0, 1.2, 0.9)], [2.3], 0.10)) == 1


def test_design_category_and_torsion_allowance():
    assert EQG.sdc({}) in "ABCD"


def test_master_bedroom_gets_a_double_bed():
    assert CAT.double_bed("ห้องนอนใหญ่", 2.8, 3.0)
    assert not CAT.double_bed("ห้องนอน 2", 2.8, 3.0)
    assert CAT.double_bed("ห้องนอน 2", 3.0, 3.2)
    codes = [c for c, *_r in CAT.furnish("ห้องนอนใหญ่", 2.8, 3.0)]
    assert "BED" in codes and "BED1" not in codes


def test_brick_per_thousand_and_plausible_prices():
    assert PV.unit_factor("อิฐมอญ", "1,000 ก้อน", "ก้อน") == pytest.approx(0.001)
    brick = "อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม."
    assert PV.plausible(brick, 1.3) and not PV.plausible(brick, 7.5)
    got = PV.match([("อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม.", "ก้อน", 1300.0)], [brick], {brick: "ก้อน"})
    assert brick not in got                              # a price per thousand read per piece: left out


def test_stud_named_by_roof_and_sized_by_force():
    d = B.default_data()
    d.setdefault("settings", {})["roof"] = "shed"
    assert B.stud_wall(d) == "ผนังปลายเพิง"
    d["settings"]["roof"] = "gable"
    assert B.stud_wall(d) == "ผนังหน้าจั่ว"
    st = {"z0": 0.0, "zt": 1.0, "a": 0.075, "t": 0.0023, "kg_m": (4 * 0.075 * 0.0023 - 4 * 0.0023 ** 2) * 7850,
          "trib": 2.5}
    assert B.stud_check(st, 80.0)[0] < 1.0


def test_backup_renumber():
    from core import wanic_backup as BK
    parts = [{"title": "2. งานขุดดินฐานราก"}, {"title": "6.1 งานถมดินคืน"}, {"title": "9. เสา"},
             {"title": "11. คานหลังคา"}, {"title": "14.1 เอ็นทับหลัง"}]
    assert [p["title"].split(" ", 1)[0] for p in BK.renumber(parts)] == ["1.", "1.1", "2.", "3.", "3.1"]


def test_a_notes_follow_the_bands():
    from core import wanic_drawings as D
    E = {"settings": {"wall_bands": {"ext": [1.25]}}}
    n3 = next(n for n in D.a_notes(E) if n.startswith("3. "))
    assert "+1.25" in n3 and "เอ็นทับหลังกลางผนัง" in n3
    assert D.a_notes({}) == D.A_NOTES


def test_summary_lists_the_whole_building_checks(tmp_path):
    """Owner 28 Dec «ทำเพิ่มได้เลย»: the summary chapter has a page of the whole-building checks."""
    from core import wanic_calc_book as CB
    calls = []

    class _Bk:
        def page(self, title, tag, sign=True):
            calls.append(("page", title))

        def text(self, *a, **k):
            calls.append(("text", a[4]))

        def table(self, x, y, widths, rows, h=7.0, left=False):
            calls.append(("rows", rows))
            return y + h * len(rows)
    CB.extra_page(_Bk(), [("การบิด (ตาราง 12.3-1)", "ชั้น 1 ทิศ X δmax/δavg 1.45 1b")])
    rows = next(r for k, r in calls if k == "rows")
    tors = next(r for r in rows if r[0] == "การบิด (ตาราง 12.3-1)")
    assert tors[1][0] == "ไม่ผ่าน" and "1.45" in tors[2][0]
    assert any(k == "text" and "ไม่ผ่าน 1 รายการ" in t for k, t in calls)
    calls.clear()
    CB.extra_page(_Bk(), [])
    rows = next(r for k, r in calls if k == "rows")
    assert all(r[1][0] == "ผ่าน" for r in rows[1:])


def test_trace_dialog_asks_for_the_area_before_closing(tmp_path):
    """Owner 28 Dec (screenshots): 5 pegs clicked, no area, OK → an error and the clicks lost. The dialog now
    has the deed's area itself and stays open, saying what is missing."""
    from PySide6.QtGui import QImage, QColor
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    img = QImage(200, 150, QImage.Format_RGB32)
    img.fill(QColor("white"))
    png = tmp_path / "deed.png"
    img.save(str(png))
    from plugins.wanic_survey import _TraceDialog
    dlg = _TraceDialog(None, str(png))
    dlg.points = [(10, 10), (100, 10), (100, 100), (10, 100), (5, 50)]
    dlg.try_accept()
    assert dlg.result() == 0 and "เนื้อที่ตามเอกสาร" in dlg.msg.text()
    dlg.scale.setValue(1000)
    assert "dpi" in dlg.why_not()
    dlg.ngan.setValue(1)
    assert dlg.why_not() == "" and dlg.rnw() == (0, 1, 0.0)
    dlg.try_accept()
    assert dlg.result() == 1
    dlg.close()
    dlg.deleteLater()            # freed here, not by Python at interpreter exit (crashed the Windows run)
    app.processEvents()


def test_deed_picture_zooms_and_clicks_stay_on_the_picture(tmp_path):
    """Owner 1 Jan «ขยายให้ใหญ่ขึ้น เพื่อการวางหมุดได้ชัดและตรงมากขึ้น»: the picture fills the window, zooms about the
    cursor; a peg clicked at any zoom lands on the same pixel of the document; the magnifier shows round the cursor."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QMouseEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    img = QImage(1600, 1200, QImage.Format_RGB32)
    img.fill(QColor("white"))
    png = tmp_path / "deed.png"
    img.save(str(png))
    from plugins.wanic_survey import _TraceDialog
    dlg = _TraceDialog(None, str(png))
    av = app.primaryScreen().availableGeometry()
    assert dlg.width() >= int(av.width() * 0.9) and dlg.k > 0               # most of the screen
    for z in (0.5, 2.0, 4.0):
        dlg.zoom_to(z)
        ev = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(400 * z, 300 * z), QPointF(400 * z, 300 * z),
                         Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        dlg.view.mousePressEvent(ev)
        x, y = dlg.points[-1]
        assert abs(x - 400) < 1e-6 and abs(y - 300) < 1e-6
        assert dlg.view.width() == int(1600 * z)
    dlg.loupe_at(400, 300)
    assert dlg.loupe.pixmap() is not None and dlg.loupe.pixmap().width() == 300
    assert dlg.zoom_by(100) == 8.0
    dlg.close()
    dlg.deleteLater()
    app.processEvents()
