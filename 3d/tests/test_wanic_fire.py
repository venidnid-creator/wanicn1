# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข12: การทนไฟ — กฎกระทรวง 2566 ข้อ 21–24, ประกาศ มท. 2567 ตาราง 17–18."""
from __future__ import annotations

from core import wanic_advice as AD
from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_fire as FI
from core import wanic_rc as R


def _bldg(use, n=2, xs=(4.0, 4.0), ys=(4.0, 3.0)):
    d = B.default_data()
    R.apply_grid(d, list(xs), list(ys), n)
    d["calc"] = {"use": use}
    return d


def test_a_house_needs_no_rating():
    req = FI.requirements(_bldg("house"))
    assert not req["applies"] and not req["hours"] and not FI.checks(_bldg("house"))


def test_a_hospital_two_hours_at_the_top_and_the_least_sizes():
    d = _bldg("hospital", n=2)
    req = FI.requirements(d)
    assert req["applies"] and req["hours"] == {0: 2, 1: 2}
    got = FI.checks(d)
    cols = [g for g in got if g[0] == "column"]
    assert cols and all(g[4] == 250 for g in cols)                 # columns 20 cm < 25 cm
    assert any(g[0] == "cover" for g in got)                       # 35 mm < 50 mm
    res = C.analyse(d)
    bad = [m for m in res["members"] if " ทนไฟ ชั้น " in m.name]
    assert bad and all(not m.ok for m in bad)
    fix = AD.member_fix(res, d, next(m for m in bad if m.group == "column"))
    assert fix["changes"].get("b", 0) >= 0.25 and fix["changes"].get("h", 0) >= 0.25


def test_floors_counted_from_the_top():
    d = _bldg("hotel_like", n=6)
    d["calc"]["use"] = "condo"
    h = FI.requirements(d)["hours"]
    assert [h[f] for f in range(6)] == [2, 2, 1, 1, 1, 1]          # 1–4 from the top 1 h, 5–14 2 h


def test_auto_design_makes_them_pass():
    from core import wanic_autodesign as AU
    d = _bldg("hospital", n=2)
    lines = AU.fire_sizes(d)
    assert lines and not [g for g in FI.checks(d) if g[0] in ("slab", "column")]


def test_the_cover_is_set_by_the_fix_and_used_everywhere():
    from core.wanic_fix_view import apply
    from core import wanic_cutting as CT
    d = _bldg("hospital", n=2)
    res = C.analyse(d)
    rows = [m for m in res["members"] if " ทนไฟ ระยะหุ้ม " in m.name]
    assert {m.name.split(" ")[0] for m in rows} == {"PC1", "C1"}          # the stumps too
    curve0 = C.pm_curve(B.library_of(d)["C1"], C.basis(d))
    for row in rows:
        fix = AD.member_fix(res, d, row)
        assert fix["changes"] == {"cover": 0.05}
        apply(d, fix, fix["changes"])
    sp = B.library_of(d)["C1"]
    assert R.cover_of(sp) == 0.05
    assert max(m for m, _p in C.pm_curve(sp, C.basis(d))) < max(m for m, _p in curve0)   # less lever arm
    res = C.analyse(d)
    assert not [m for m in res["members"] if m.name.startswith("C1 ทนไฟ ระยะหุ้ม")]
    tie = next(it for it in CT.items(B.elements(d)) if it.group == "เสา" and it.bar == "ปลอก")
    assert abs(tie.length - (2 * (0.2 + 0.2 - 4 * 0.05) + 2 * 0.075)) < 1e-6
    from core import wanic_drawings as D
    assert "5.0 ซม. (ทนไฟ" in D.col_cover_text(B.elements(d))


def test_exit_signs_and_emergency_lights_for_a_dormitory():
    from core import wanic_building as B, wanic_rc as R, wanic_fire as FI, wanic_std_ee as EE
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [3.5, 1.5, 3.5], 1)
    assert not FI.exit_lighting(d)["applies"]                     # a one-storey house: none
    d.setdefault("calc", {})["use"] = "condo"
    for f in d["floors"]:
        f["rooms"] = [dict(name="ห้องนอน 1", x=0, y=0, w=8, d=3.5), dict(name="ทางเดิน", x=0, y=3.5, w=8, d=1.5),
                      dict(name="ห้องนอน 2", x=0, y=5, w=8, d=3.5)]
    assert FI.exit_lighting(d)["applies"]
    E = B.elements(d)
    E["_data"] = d
    pts = EE.exit_points(E, 0)
    assert any(k == "emer" for k, _x, _y in pts)


def test_location_map_and_opening_detail_draw():
    from core import wanic_drawings as D, wanic_struct_sheets as SS

    sh = D.Sheet("t", "t")
    assert D.location_map(sh, 0, 100, 90, 60, {"location": "จ.ภูเก็ต"}) == 40
    assert SS.slab_opening_detail(D.Sheet("t", "t"), 0, 100) < 100


def test_fire_law_2563_replaces_47_and_lists_its_buildings():
    """กฎกระทรวงการแก้ไขอาคาร … อัคคีภัย พ.ศ. 2563 (sent by the owner): ข้อ 1 repeals ฉบับที่ 47 (2540);
    ข้อ 2 «อาคารขนาดใหญ่» > 2,000 ตร.ม., «สำนักงาน» ≥ 300 ตร.ม.; ข้อ 5 (2) sign letters ≥ 10 cm."""
    from core import wanic_building as B, wanic_rc as R, wanic_fire as FI
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    assert not FI.exit_lighting(d)["applies"]
    d.setdefault("calc", {})["use"] = "office"                    # 32 ตร.ม. office: below 300
    assert not FI.exit_lighting(d)["applies"]
    d["floors"][0]["rooms"] = [dict(name="สำนักงาน", x=0, y=0, w=20, d=16)]   # 320 ตร.ม.
    r = FI.exit_lighting(d)
    assert r["applies"] and "สำนักงาน" in r["why"][0] and "2563" in r["law"] and "47" in r["law"]
    d["calc"]["use"] = "warehouse"
    d["floors"][0]["rooms"] = [dict(name="คลังสินค้า", x=0, y=0, w=10, d=8)]
    assert FI.exit_lighting(d)["applies"]
    d["calc"]["use"] = "house"
    d["floors"][0]["rooms"] = [dict(name="โถง", x=0, y=0, w=50, d=45)]          # 2,250 ตร.ม.
    assert "อาคารขนาดใหญ่" in FI.exit_lighting(d)["why"][0]
    assert FI.SIGN_LETTER >= 0.10
    import inspect
    from core import wanic_std_ee as EE
    assert "47 (2540)" not in inspect.getsource(EE).replace("แทนฉบับที่ 47 (2540)", "")


def test_title_block_prints_licences_drawn_by_revision_and_addresses():
    """Owner 15 Dec «Title block คุณออกแบบมาได้เลย»: licence under each sign line, เขียนแบบ, แก้ไขครั้งที่,
    owner's and office's address (A01 set), copyright note."""
    from core import wanic_drawings as D
    sh = D.Sheet("A-01", "ทดสอบ", "1:100")
    info = {"project": "บ้าน", "owner": "นาย ก", "owner_addr": "1 หมู่ 2 จ.ภูเก็ต", "office_addr": "โทร. 0",
            "signers": {"วิศวกรรมโครงสร้าง": "นาย ข"}, "licences": {"วิศวกรรมโครงสร้าง": "สย. 999"},
            "revision": "2", "rev_note": "แก้ไขตามความเห็น", "drawn_by": "นาย ค"}
    D.frame(sh, info, 1)
    texts = " | ".join(str(it) for it in sh.items if it[0] == "text")
    for w in ("เลขทะเบียน สย. 999", "นาย ข", "เขียนแบบ", "นาย ค", "แก้ไขครั้งที่", "แก้ไขตามความเห็น",
              "1 หมู่ 2 จ.ภูเก็ต", "โทร. 0", "ลิขสิทธิ์"):
        assert w in texts, w


def test_furniture_stays_inside_the_room_walls_in_the_model():
    """Owner 15 Dec: a wardrobe stuck out through the wall — every piece is slid back inside."""
    from core import wanic_building as B, wanic_rc as R
    d = B.default_data(); R.apply_grid(d, [3.0, 3.0], [3.0], 1)
    f = d["floors"][0]
    f["rooms"] = [dict(id="r1", name="ห้องนอน 1", x=0, y=0, w=3, d=3),
                  dict(id="r2", name="ห้องนอน 2", x=3, y=0, w=3, d=3)]
    f["fixtures"] = [{"id": "x1", "type": "WR", "x": 0.05, "y": 1.5, "dir": 1},
                     {"id": "x2", "type": "WR", "x": 2.9, "y": 1.5, "dir": 1},
                     {"id": "x3", "type": "WR", "x": 1.5, "y": 2.95, "dir": 0}]
    E = B.elements(d)
    rm = f["rooms"][0]
    ix0, iy0, ix1, iy1 = B.room_inner(E, rm, 0)
    got = [e for e in E["fixtures"] if e["fx"]["id"] in ("x1", "x2", "x3")]
    assert len(got) == 3
    for e in got:
        x0, y0, x1, y1 = B._fixture_box(e["fx"])[:4]
        assert ix0 - 1e-6 <= x0 and x1 <= ix1 + 1e-6 and iy0 - 1e-6 <= y0 and y1 <= iy1 + 1e-6
    assert f["fixtures"][0]["x"] == 0.05            # the document is not changed


def test_carport_question_reads_the_clicked_button_before_it_is_deleted():
    import inspect
    from plugins import wanic_building as P
    src = inspect.getsource(P)
    i = src.index("def _ask_carport")
    body = src[i:i + 4000]
    assert "buttonClicked.connect" in body and "clickedButton()" not in body
