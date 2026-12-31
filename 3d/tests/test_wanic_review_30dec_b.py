# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec «แก้ไขทั้งหมด» on the gable set: the book written whole or not at all, the book's footing checks
the same as the calculation's, the narrow hall's name along it, ปร.4 in baht and satang."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_house_gallery as HG

CODE = "WANICNSURVEY-GABLE-1-012"


def test_book_card_footing_pressure_matches_the_calculation_after_design():
    from core import wanic_advice as AD, wanic_autodesign as AU, wanic_calc as C, wanic_calc_cards as CC
    d = HG.house_data(CODE)
    d["province"] = "ภูเก็ต"
    AU.design(d)
    r = C.analyse(d)
    q_calc = {m.name.split(" ")[0]: m.ratio for m in r["members"] if m.group == "footing"}
    for row in CC.footing_rows(r, d):
        if row["mark"].startswith("CF") and row["mark"] in q_calc:
            # the calculation's ratio is the worst of its checks (soil, bending, shear): the card's soil pressure is
            # the same or, where the slab's own check governs (review 31 Dec: CF1 by its bars), below it
            assert row["q"] / row["soil"] <= q_calc[row["mark"]] + 0.01, row["mark"]
            assert bool(row["ok"]) == (q_calc[row["mark"]] <= 1.0 + 1e-9), row["mark"]
    CC.attach_lateral_moments(r, d)
    assert AD.advise(r, d) == []


def test_book_written_whole_or_not_at_all(tmp_path, monkeypatch):
    from core import wanic_calc as C, wanic_calc_book as BK
    d = HG.house_data(CODE)
    path = tmp_path / "book.pdf"
    path.write_bytes(b"old")
    calls = {"n": 0}
    real = BK._write

    def boom(*a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("cut")
        return real(*a, **k)
    monkeypatch.setattr(BK, "_write", boom)
    try:
        BK.make_book(C.analyse(d), d, str(path), {})
    except RuntimeError:
        pass
    assert path.read_bytes() == b"old" and not (tmp_path / "book.pdf.part").exists()


def test_narrow_hall_name_reads_along_it():
    from core import wanic_drawings as D
    d = HG.house_data(CODE)
    hall = next(r for r in d["floors"][0]["rooms"] if r["name"].startswith("โถง"))
    v = lambda x, y: (x * 10.0, y * 10.0)          # noqa: E731 - 1:100 in mm
    assert D._narrow_room(v, hall, hall["name"])
    bed = next(r for r in d["floors"][0]["rooms"] if r["name"] == "ห้องนอนใหญ่")
    assert not D._narrow_room(v, bed, bed["name"])


def test_pr4_amounts_in_baht_and_satang():
    from core import wanic_quantities as Q, wanic_takeoff as T
    d = HG.house_data(CODE)
    r = Q.priced(d)
    td = {"settings": {}, "rates": Q.to_rates(r)}
    sh = T._pr4(T.compute([], td), T.settings_of(td))
    nums = [c for row in sh.rows for c, _s in row if isinstance(c, float)]
    assert nums and all(abs(x * 100 - round(x * 100)) < 1e-6 for x in nums)


def test_wide_dome_designs_in_seconds():
    """Owner 30 Dec «Not Responding»: a football dome with 20 m of run-off (a 108 m arch) took minutes."""
    import time
    from core import wanic_building as B, wanic_dome as DM
    d = B.default_data()
    d["floors"] = []
    d["dome"] = {"on": True, "court": "football", "length": 105, "width": 68, "runoff": 20, "count": 1, "col_h": 6,
                 "rise_ratio": 0.15, "bay_max": 6}
    t = time.time()
    r = DM.design(d)
    assert time.time() - t < 30 and r["members"]


def test_arched_buildings_have_elevations_and_roof_plan():
    from core import wanic_building as B, wanic_drawings as D
    d = B.default_data()
    d["floors"] = []
    d["boxing"] = {"on": True, "size": "M", "frame": "arch"}
    titles = [s.title for s in D.build_set(d, {"project": "x"})]
    assert "รูปด้านค่ายมวย" in titles and "ผังหลังคา แป และค้ำยันค่ายมวย" in titles
