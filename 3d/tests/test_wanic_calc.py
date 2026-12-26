# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""คำนวณโครงสร้าง: the continuous-beam solver against textbook cases,
section properties, the load path and the capacity checks."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import wanic_building as B
from core import wanic_calc as C


def test_simple_span_udl_and_point_load():
    r = C.solve_beam([C.Span(4.0, 1000.0)])
    assert r.Mmax == pytest.approx(1000 * 16 / 8, rel=1e-3)          # wL²/8
    assert r.reactions == pytest.approx([2000.0, 2000.0])
    r = C.solve_beam([C.Span(4.0, 0.0, [(2.0, 1000.0)])])
    assert r.Mmax == pytest.approx(1000 * 4 / 4, rel=1e-3)           # PL/4


def test_two_and_three_equal_spans():
    r = C.solve_beam([C.Span(1, 1), C.Span(1, 1)])
    assert r.Mmin == pytest.approx(-0.125)                          # −wL²/8 over the middle
    assert r.reactions == pytest.approx([0.375, 1.25, 0.375])
    assert r.Mmax == pytest.approx(0.0703, abs=1e-3)                 # 9/128 wL²
    r = C.solve_beam([C.Span(1, 1)] * 3)
    assert r.Mmin == pytest.approx(-0.1, abs=1e-6)                   # −wL²/10
    assert r.reactions == pytest.approx([0.4, 1.1, 1.1, 0.4])


def test_section_properties_of_a_lip_channel_and_timber():
    s = C.section("C 75×45×15×2.3")
    assert s["kg_m"] == pytest.approx(3.08, abs=0.01)                 # มอก. 1228 / JIS G 3350 table: 3.08 kg/m
    assert 3.0e-7 < s["I"] < 4.5e-7
    t = C.section('ไม้ 2"×6" (50×150)')
    assert t["timber"] and t["I"] == pytest.approx(0.05 * 0.15 ** 3 / 12, rel=1e-3)


def _house(rooms):
    d = B.default_data()
    d["floors"][0]["rooms"] = rooms
    d["settings"]["roof"] = "gable"
    return d


def test_the_whole_house_has_every_kind_and_the_loads_add_up():
    d = _house([dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)])
    res = C.analyse(d)
    groups = {m.group for m in res["members"]}
    assert groups == {"roof", "slab", "beam", "column", "footing"}
    beams = [m for m in res["members"] if m.group == "beam"]
    assert all(m.diagram is not None for m in beams)
    cols = dict(res["columns"])
    assert cols[(4.0, 0.0)] > cols[(0.0, 0.0)] * 1.5                  # the middle column carries more
    # a lighter floor load gives smaller column loads
    d["calc"] = {"ll_floor": 50.0}
    light = dict(C.analyse(d)["columns"])
    assert light[(4.0, 0.0)] < cols[(4.0, 0.0)]


def test_wsd_and_piles():
    d = _house([dict(name="a", x=0, y=0, w=4, d=4)])
    d["calc"] = {"method": "WSD"}
    d.setdefault("library", {})["F1"] = {"kind": "footing", "piles": 2}
    res = C.analyse(d)
    assert res["basis"]["method"] == "WSD"
    f = [m for m in res["members"] if m.group == "footing"]
    assert f and all("เข็ม 2 ต้น" in m.name for m in f)
    assert all(0.0 < m.ratio for m in res["members"] if not m.name.startswith(("พื้นที่หลังคา", "วัสดุมุง")))   # those rows: information


def test_pdf_report(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.wanic_calc_view import report_pdf
    d = _house([dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=3, d=4)])
    report_pdf(C.analyse(d), d, tmp_path / "calc.pdf")
    data = (tmp_path / "calc.pdf").read_bytes()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") >= 1


def test_slab_coefficients_and_edge_continuity():
    assert C.slab_moment(1.0, 0) == pytest.approx(0.033)              # interior panel
    assert C.slab_moment(1.0, 4) == pytest.approx(0.050)              # all edges discontinuous
    assert C.slab_moment(0.5, 2) == pytest.approx(0.090)
    assert C.slab_moment(0.95, 1) == pytest.approx((0.041 + 0.048) / 2)
    rooms = [dict(x=0, y=0, w=4, d=4), dict(x=4, y=0, w=4, d=4), dict(x=0, y=4, w=4, d=3)]
    assert C.discontinuous_edges(rooms[0], rooms) == 2
    assert C.discontinuous_edges(rooms[1], rooms) == 3
    assert C.discontinuous_edges(dict(x=0, y=0, w=4, d=4), []) == 4


def test_column_interaction_curve_and_ratio():
    curve = C.pm_curve(B.DEFAULT_LIB["C1"], C.basis({}))
    p0 = curve[0][1]
    assert p0 == pytest.approx(0.8 * 0.7 * (0.85 * 240 * (400 - 4.52) + 4000 * 4.52), rel=0.01)
    assert curve[-2][1] == 0.0 and curve[-2][0] > 0                  # pure bending …
    assert curve[-1][0] == 0.0 and curve[-1][1] < 0                  # … then on to pure tension (15 Dec)
    assert max(m for m, _ in curve) > curve[-2][0]                    # the balance point bulges out
    assert C.pm_ratio(curve, 0.0, p0 / 2) == pytest.approx(0.5, abs=0.01)
    assert C.pm_ratio(curve, 5000.0, 10000.0) > 1.0


def test_wind_uplift_on_a_light_roof():
    d = _house([dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)])
    d["calc"] = {"wind": 100.0}
    roof = [m for m in C.analyse(d)["members"] if m.group == "roof"]
    assert any("แรงลม" in m.name for m in roof)
    assert any("จุดยึด" in m.name for m in roof)
    d["calc"] = {"wind": 0.0}
    assert not any("แรงลม" in m.name for m in C.analyse(d)["members"])


def test_the_a3_booklet(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.wanic_calc_book import make_book
    d = _house([dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)])
    res = C.analyse(d)
    assert res["cards"] and all(c["P"] > 0 for c in res["cards"])
    stump = max(c["P"] for c in res["cards"] if c["floor"] < 0)
    col = max(c["P"] for c in res["cards"] if c["floor"] == 0)
    assert stump > col                                              # the stump carries the ground beams too
    n = make_book(res, d, tmp_path / "book.pdf", {"project": "ทดสอบ", "engineer": "ผู้คำนวณ"})
    beams = sum(1 for m in res["members"] if m.group == "beam")
    assert n >= 2 + beams + 1
    assert (tmp_path / "book.pdf").read_bytes().startswith(b"%PDF")


def test_presets_and_bar_grade_follow_the_basis():
    from core import wanic_rc as R
    d = R.apply_grid(B.default_data(), [4, 4], [4, 4], 1)
    bar = R.parse_bar("2-DB12")
    for k in ("sdm", "wsd"):
        d["calc"] = dict(C.PRESETS[k][1])
        b_ = C.basis(d)
        assert C.fy_of(bar, b_) == b_["fy_db"]
    assert C.fs_of(bar, {"fy_db": 3000.0}) == 1500.0
    assert C.fs_of(bar, {"fy_db": 4000.0}) == 1700.0                  # owner 22 Dec: SD40 → 1,700
    assert C.fs_of(R.parse_bar("RB9@0.15"), {"fy_rb": 2400.0}) == 1200.0
    d["calc"] = dict(C.PRESETS["sdm"][1])
    hi = C.analyse(d)
    d["calc"] = dict(C.PRESETS["wsd"][1])
    lo = C.analyse(d)
    assert len(hi["members"]) == len(lo["members"])
    assert {v for _t, v in C.LIVE_LOADS} >= {200.0, 250.0, 300.0, 400.0, 500.0}       # กฎกระทรวง 2566 ข้อ 11
    assert C.basis({})["ll_floor"] == 200.0 and C.basis({})["ll_roof"] == 50.0


def test_reserve_in_plain_words():
    from core import wanic_calc as C
    m = C.Member("column", "C1", "", "", 0.5, True)
    m.qty, m.qty_unit = 10.0, "ตัน ต่อเสา 1 ต้น"
    assert abs(m.reserve - 10.0) < 1e-9
    assert "รับเพิ่มได้อีก ≈ 10.0 ตัน" in m.reserve_text()
    m.ratio = 1.25
    assert m.reserve < 0 and "เกินกำลังอยู่ ≈ 2.0 ตัน" in m.reserve_text()
    s = C.Member("slab", "S1", "", "", 0.1, True)
    s.qty, s.qty_unit, s.qty_factor = 500.0, "กก./ตร.ม.", 1.7
    assert "มากกว่า 5 เท่า" in s.reserve_text()
    rs = C.reserve_summary([m, s])
    assert [g for g, _t, _ok in rs] == ["slab", "column"] and rs[1][2] is False


def test_acting_and_capacity_in_plain_words():
    """รายการคำนวณ: every member says the load that acts, the load it can
    take and the share used, for someone who cannot read a calculation."""
    from core import wanic_calc as C
    m = C.Member("column", "C1", "", "", 0.5, True)
    m.qty, m.qty_unit = 10.0, "ตัน ต่อเสา 1 ต้น"
    t = m.plain_text()
    assert "น้ำหนักที่กระทำ ≈ 10.0 ตัน" in t and "รับได้ ≈ 20.0 ตัน" in t and "ใช้กำลังไป 50 %" in t
    assert "ผ่าน" in t and "รับเพิ่มได้อีก ≈ 10.0" in t
    m.ratio = 1.25
    assert "ไม่ผ่าน" in m.plain_text() and "เกินอยู่ ≈ 2.0" in m.plain_text()
    s = C.Member("slab", "S1", "", "", 0.4, True)
    s.qty, s.qty_unit, s.qty_factor = 500.0, "กก./ตร.ม.", 1.7
    assert "ใช้กำลังไป 40 %" in s.plain_text() and "รับเพิ่มได้อีก" in s.plain_text()
    text, ok = C.plain(3.0, 4.0, "ตัน-ม.", "โมเมนต์", 2)
    assert ok and "รับได้ 4.00 ตัน-ม." in text and "ใช้ไป 75 %" in text
    assert C.plain(5.0, 4.0, "ตัน")[1] is False


def test_the_book_shows_acting_and_capacity(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_rc as R
    from core.wanic_calc_book import beam_plain, make_book
    d = {"floors": [{"rooms": []}], "settings": {}}
    R.apply_grid(d, [4, 4], [4], 1, [])
    res = C.analyse(d)
    beam = next(m for m in res["members"] if m.group == "beam" and hasattr(m.diagram, "spec"))
    lines, _ok = beam_plain(beam.diagram)
    assert lines[0].startswith("ช่วงที่ 1") and any("รับได้" in t and "ใช้ไป" in t for t in lines)
    n = make_book(res, d, tmp_path / "book.pdf", {"project": "ทดสอบ"})
    assert n > 5 and (tmp_path / "book.pdf").stat().st_size > 10000
    assert B is not None


def test_beam_dead_and_live_apart_and_pictures_for_slabs_and_footings():
    """ข3: every beam carries its dead and live load apart (service) —
    1.4·R(DL) + 1.7·R(LL) is the factored reaction — and every slab and
    spread footing has its load-behaviour picture."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication
    from core import wanic_calc_view as V
    QApplication.instance() or QApplication([])
    from tests.test_wanic_fail import _house
    res = C.analyse(_house())
    beams = [m for m in res["members"] if m.group == "beam" and m.diagram is not None]
    assert beams
    for m in beams:
        c = m.diagram.cases
        assert c["DL"].reactions and any(c["LL"].reactions)
        for a, b, r in zip(c["DL"].reactions, c["LL"].reactions, m.diagram.reactions):
            assert abs(c["fd"] * a + c["fl"] * b - r) <= 1e-6 * max(1.0, abs(r))
    kinds = {m.picture["kind"] for m in res["members"] if m.picture}
    assert {"slab", "footing"} <= kinds
    img = QImage(900, 480, QImage.Format_ARGB32)
    for m in [beams[0]] + [m for m in res["members"] if m.picture][:3]:
        p = QPainter(img)
        V.draw_any(p, QRectF(0, 0, 900, 480), m.diagram if m.diagram is not None else m.picture, m.name)
        p.end()


def test_live_load_reduction_by_floor_from_the_roof():
    """กฎกระทรวง 2566 ข้อ 13: off by default; on, the floors 3+ under the roof cut 10 % … 50 %."""
    from core import wanic_rc as R
    assert [C.ll_reduction(i) for i in range(9)] == [0, 0, 0, 0.10, 0.20, 0.30, 0.40, 0.50, 0.50]

    def pu(**calc):
        d = B.default_data()
        R.apply_grid(d, [4.0, 4.0], [4.0, 4.0], 6)
        d["calc"] = calc
        res = C.analyse(d)
        col = next(m for m in res["members"] if m.group == "column" and "(4.00, 4.00)" in m.name
                   and "ตอม่อ" not in m.name)
        cards = {c["floor"]: c["P"] for c in res["cards"] if (c["x"], c["y"]) == (4.0, 4.0)}
        return float(col.demand.split("Pu = ")[1].split(" ")[0]), cards, col.note
    full, c0, _n = pu()
    cut, c1, note = pu(ll_reduce=True)
    assert cut < full and "ข้อ 13" in note
    assert c1[3] == c0[3] and c1[4] == c0[4] and c1[5] == c0[5]   # the top three: nothing off
    assert c1[2] < c0[2]
    heavy, _c, _n = pu(ll_reduce=True, ll_floor=600.0)             # ข้อ 14: over 500 kg/m²
    assert heavy > cut
    # ข้อ 14: a school (and the other uses named) is never reduced, even ticked
    school, _c, note_s = pu(ll_reduce=True, use="school", ll_floor=200.0, auto=False)   # typed by hand
    assert school == full and "ข้อ 13" not in note_s
    assert C.no_reduction_use({"use": "hospital"}) and not C.no_reduction_use({"use": "house"})
    assert all(ll > 0 for _k, _t, ll, _no in C.OCCUPANCY)


def test_no_text_over_another_in_the_book(tmp_path, monkeypatch):
    """The owner: no red (or any) text over another on any page — table cells shrink their
    text to fit, an inner support says M− once, the «2 ช่วงแรก» note goes under the tables."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFontMetricsF
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_calc_book as CB
    from core import wanic_rc as R
    rec, page = [], [0]
    op, ot = CB.Book.page, CB.Book.text

    def pg(self, title, tag, sign=True):
        page[0] += 1
        return op(self, title, tag, sign)

    def tx(self, x, y, w, h, t, px=6.0, color=CB.INK, align=Qt.AlignLeft | Qt.AlignVCenter, bold=False):
        if str(t).strip():
            r = QFontMetricsF(CB._font(px * self.mm, bold)).boundingRect(
                QRectF(x * self.mm, y * self.mm, w * self.mm, h * self.mm), int(align), str(t))
            rec.append((page[0], QRectF(r.x(), r.y() + r.height() * 0.32, r.width(), r.height() * 0.36), str(t)))
        return ot(self, x, y, w, h, t, px, color, align, bold)
    monkeypatch.setattr(CB.Book, "page", pg)
    monkeypatch.setattr(CB.Book, "text", tx)
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0, 4.0], [4.0, 3.0], 2)
    d["province"] = "เชียงใหม่"
    d["lateral"] = {"eq_on": True}
    CB.make_book(C.analyse(d), d, str(tmp_path / "book.pdf"), {})
    bad = [(p1, s1, s2) for i, (p1, r1, s1) in enumerate(rec) for p2, r2, s2 in rec[i + 1:i + 60]
           if p1 == p2 and (lambda it: it.width() > 1.5 and it.height() > 1.5)(r1.intersected(r2))]
    assert not bad, bad[:5]


def test_a_one_storey_house_has_roof_beams_not_a_second_floor():
    """owner 27 Nov: «ในโมเดลเป็นอาคาร 1 ชั้น ในรายการคำนวณเป็น 2 ชั้น» — the beams on top of the
    columns of the last storey are roof beams."""
    d = _house([dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)])
    names = [m.name for m in C.analyse(d)["members"] if m.group == "beam"]
    assert names and not any("ชั้น 2" in n for n in names)
    assert any("ชั้นหลังคา" in n for n in names) and any("ชั้น ดิน" in n for n in names)


def test_the_book_fonts_keep_latin_digits():
    from core import wanic_calc_book as K
    f = K._font(20, True)
    tags = {bytes(t.toString()).decode() if hasattr(t.toString(), "data") else str(t.toString())
            for t in f.featureTags()}
    assert "locl" in tags and f.featureValue(K.QFont.Tag("locl")) == 0


def test_separate_buildings_are_calculated_apart():
    """owner 27 Nov: a separate one-storey building beside a two-storey one — its beams are not
    continuous with the other building's across the gap, and its top beams are roof beams."""
    import copy as _c
    d = B.default_data()
    main = [dict(name="a", x=0, y=0, w=5, d=4), dict(name="b", x=5, y=0, w=5, d=4)]
    f0 = _c.deepcopy(d["floors"][0])
    f0["rooms"] = main + [dict(name="c", x=14, y=0, w=5, d=4)]
    f1 = _c.deepcopy(d["floors"][0])
    f1["rooms"] = _c.deepcopy(main)
    d["floors"] = [f0, f1]
    d["settings"]["roof"] = "hip"
    beams = {m.name: m for m in C.analyse(d)["members"] if m.group == "beam"}
    ground = [n for n in beams if n.startswith("GB1") and "y = 0.00" in n]
    assert len(ground) == 2 and any("(x 14.00–19.00) · 1 ช่วง" in n for n in ground)
    annex_top = [n for n in beams if "x 14.00–19.00" in n and not n.startswith("GB")]
    assert annex_top and all("ชั้นหลังคา" in n for n in annex_top)
    assert all(len(beams[n].diagram.spans) == 1 for n in annex_top)


def test_auto_design_values_follow_the_code_and_the_use():
    """owner 1 Dec: «ค่าที่ใช้ในการออกแบบออโต้» + fy of RB (SR24) by วสท. beside DB."""
    d = B.default_data()
    d["calc"] = {"auto": True, "use": "office", "fc": 180.0}
    b_ = C.basis(d)
    assert b_["fc"] == 240.0 and b_["ll_floor"] == 250.0 and b_["fy_rb"] == 2400.0 and b_["fy_db"] == 4000.0
    d["calc"] = {"auto": False, "fc": 180.0}
    assert C.basis(d)["fc"] == 180.0
    assert C.is_auto({}) and not C.is_auto({"ll_floor": 600.0})


def test_a_double_ridge_is_checked_double_and_the_fix_lays_it_double():
    """Owner, 1 Dec: «ตรวจสอบกรณีใช้อกไก่คู่ … หากเป็นอกไก่เดียว ช่วยแก้ไข» — two C back to back carry
    twice; a single one that fails is laid double (the same size) by the auto design."""
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_calc as C
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=7, d=8), dict(name="ห้องนั่งเล่น", x=7, y=0, w=7, d=8),
                               dict(name="ห้องครัว", x=0, y=8, w=14, d=6)]
    d["settings"]["ridge"] = "C 150×65×20×3.2"

    def ridge():
        return next(x for x in C.analyse(d)["members"] if x.name.startswith("อกไก่"))
    d["settings"]["dbl_ridge"] = False
    single = ridge()
    assert not single.ok and "(วางเดี่ยว)" in single.name
    d["settings"]["dbl_ridge"] = True
    assert ridge().ok and "(วางคู่)" in ridge().name
    d["settings"]["dbl_ridge"] = False
    lines = AU.roof_fixes(d, C.analyse(d))
    assert lines and d["settings"]["dbl_ridge"] is True and d["settings"]["ridge"] == "C 150×65×20×3.2"
    assert ridge().ok


def test_the_book_goes_roof_to_piles_and_traces_every_column():
    """owner 16 Dec «จัดเรียงหน้ารายงานใหม่ ให้เรียง เริ่มต้นตั้งแต่หลังคา ถึงฐานราก … แต่ละจุดที่ส่งถ่ายน้ำหนัก
    ให้เขียนขั้น … พื้น 1 ทาง 2 ทาง พาดที่คานชุดไหนก็ให้บวกน้ำหนักรวมกับคานไปด้วย»."""
    from core import wanic_calc_book as CB
    from core import wanic_calc_trace as TR
    from core import wanic_rc as R
    keys = [k for k, *_r in CB.chapters(2)]
    assert keys[:6] == ["plans", "trace", "roof", "lv2", "lv1", "lv0"] and keys.index("footing") < keys.index("pile")
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 1.5], 2)
    res = C.analyse(d)
    ch = TR.chains(res, d)
    assert ch
    for c in ch:
        kinds = [s[0] for s in c["steps"]]
        assert kinds[0] == "level" and kinds[-1] == "footing" and "beam" in kinds and "column" in kinds
        txt = " ".join(s[1] for s in c["steps"])
        assert "น้ำหนักคาน" in txt and "พื้น" in txt and "กก." in txt
    # a column's own weight is its own b × h × H × concrete
    c0 = res["cards"][0]
    sp = c0["spec"]
    own = float(sp.get("b", 0.2)) * float(sp.get("h", 0.2)) * res["basis"]["concrete"] * float(c0["H"])
    col = next(s for c in ch for s in c["steps"] if s[0] == "column")
    assert "น้ำหนักเสา" in col[1]
    assert own > 0


def test_a_one_way_slab_puts_half_its_span_on_each_long_beam():
    """วสท. / ACI: a slab with S/L < 0.5 spans the short way — wS/2 on each long beam (was the two-way share)."""
    d = B.default_data()
    from core import wanic_rc as R
    R.apply_grid(d, [6.0], [2.0], 1)
    res = C.analyse(d)
    src = res["col_src"]
    labels = [(lab, w) for v in src.values() for e in v for _a, _b, ss in e["spans"] for lab, w in ss
              if "พื้นทางเดียว" in lab]
    assert labels
    q = float(labels[0][0].split("พื้นทางเดียว ")[1].split(" ")[0].replace(",", ""))
    assert any(abs(w - q * 1.0) < 1.0 for _l, w in labels)          # S/2 = 1.0 m on the long beams


def test_a_long_formula_without_a_dot_takes_two_lines_in_its_cell(tmp_path, monkeypatch):
    """The rafter seat's uplift ran over the next cell with the wider Tahoma of Windows (24 Dec)."""
    from PySide6.QtGui import QFontMetricsF
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_calc_book as CB
    font = CB._font

    def wide(px, bold=False):
        f = font(px, bold)
        f.setStretch(130)
        return f
    monkeypatch.setattr(CB, "_font", wide)
    seen = []

    def tx(self, x, y, w, h, t, px=6.0, *a, **k):
        seen.append((t, w * self.mm, QFontMetricsF(CB._font(px * self.mm)).horizontalAdvance(t)))
    bk = CB.Book(str(tmp_path / "t.pdf"), {})
    monkeypatch.setattr(CB.Book, "text", tx)
    t = "T = 16.0 × 1.00 × (1.75 + 0.60) / cosθ + 0.8 × 60 × 1.00 × 0.60 = 72 กก./จุด"
    bk.table(10, 10, [76, 64], [[t, "4,157 กก."]], left=True)
    halves = [s for s in seen if s[0] != "4,157 กก."]
    assert len(halves) == 2 and " ".join(s[0] for s in halves) == t
    assert all(need <= room for _t, room, need in seen)
    bk.p.end()
