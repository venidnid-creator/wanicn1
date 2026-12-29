# SPDX-License-Identifier: GPL-3.0-or-later
"""ผังเมืองและข้อกำหนดที่ดินรายจังหวัด (owner 29 Dec)."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_zoning as Z


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


def test_phuket_has_its_plan_and_environment_notice(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    docs = Z.documents("ภูเก็ต", today=dt.date(2026, 12, 29))
    kinds = {d["kind"] for d in docs}
    assert {"ผังเมืองรวม", "เขตคุ้มครองสิ่งแวดล้อม"} <= kinds and len(docs) >= 2
    plan = next(d for d in docs if d["kind"] == "ผังเมืองรวม")
    assert plan["state"] == "หมดอายุ" and "ราชกิจจานุเบกษา" in plan["why"]     # past its 5 years: checked
    env = next(d for d in docs if d["kind"] == "เขตคุ้มครองสิ่งแวดล้อม")
    assert env["state"] == "ใช้บังคับ" and env["cancels"]


def test_plan_colours_and_rules_from_the_regulation(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    zs = Z.plan_zones("ภูเก็ต")
    colours = [z["colour"] for z in zs]
    for c in ("สีเหลือง", "สีส้ม", "สีแดง", "สีม่วง", "สีเขียว", "สีน้ำเงิน"):
        assert c in colours
    green = next(z for z in zs if z["colour"] == "สีเขียว")
    assert green["other_pct"] == 5 and any("อาคารอยู่อาศัยรวม" in p for p in green["prohibited"])
    assert green["article"] == "ข้อ 12"


def test_check_says_what_is_forbidden_and_why(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    res = Z.check("ภูเก็ต", "สีเหลือง", "โรงงาน")
    assert any(s == "ห้าม" and "โรงงาน" in t for s, t in res)
    res = Z.check("ภูเก็ต", "สีเหลือง", "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)")
    assert any(s == "ได้" for s, _t in res) and not any(s == "ห้าม" for s, _t in res)
    assert any("ข้อ 7" in t for _s, t in res)                                   # the article is named


def test_new_notice_cancels_or_amends(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    d = Z.add_document("ภูเก็ต", {"kind": "ผังเมืองรวม", "id": "ผังเมืองรวมภูเก็ต ฉบับใหม่", "title": "ฉบับใหม่",
                                 "effective": "2026-06-01"}, cancels=True)
    assert "ผังเมืองรวมจังหวัดภูเก็ต พ.ศ. 2554" in d["cancels"]
    st = {x["id"]: x["state"] for x in Z.documents("ภูเก็ต")}
    assert st["ผังเมืองรวมจังหวัดภูเก็ต พ.ศ. 2554"] == "ยกเลิก" and st["ผังเมืองรวมภูเก็ต ฉบับใหม่"] == "ใช้บังคับ"
    d2 = Z.add_document("ภูเก็ต", {"kind": "เขตคุ้มครองสิ่งแวดล้อม", "id": "แก้ไขเพิ่มเติม", "title": "ฉบับที่ 2",
                                  "effective": "2026-07-01"}, cancels=False)
    assert d2["amends"] and Z.documents("ภูเก็ต")


def test_landsmaps_coordinate_is_read():
    assert Z.parse_landsmaps("ค่าพิกัดแปลง 8.03380725,98.33003732") == (8.03380725, 98.33003732)
    assert Z.parse_landsmaps("123") is None


def test_dialog_turns_the_landsmaps_point_into_utm(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_zoning_ui import ZoningDialog
    dl = ZoningDialog(None, "ภูเก็ต")
    dl.paste.setText("8.03380725,98.33003732")
    dl.use_paste()
    assert 420_000 < dl.e.value() < 432_000 and 880_000 < dl.n.value() < 895_000
    dl.colour.setCurrentIndex(dl.colour.findData("สีเขียว"))
    dl.use.setCurrentIndex(dl.use.findData("โรงงาน"))
    assert "✗ ห้าม" in dl.out.toPlainText()


def test_environment_areas_of_the_2567_notice(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    assert Z.env_zone_of("ภูเก็ต", shore_m=30)["no"] == "1"
    assert Z.env_zone_of("ภูเก็ต", shore_m=120)["height"] == 12
    assert Z.env_zone_of("ภูเก็ต", shore_m=300)["height"] == 16
    assert Z.env_zone_of("ภูเก็ต", shore_m=2000)["height"] == 23           # the rest of the island
    assert Z.env_zone_of("ภูเก็ต", shore_m=120, z_msl=60)["no"] == "5"     # the height first («เว้นแต่ 5 และ 6»)
    assert Z.env_zone_of("ภูเก็ต", z_msl=95)["forbid"]
    res = Z.check("ภูเก็ต", "สีเหลือง", "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)", height=14.0, shore_m=120)
    assert any(s == "ห้าม" and "12" in t for s, t in res)
    assert any(s == "ห้าม" and "20 ม." in t for s, t in Z.check("ภูเก็ต", "สีเหลือง", "โรงแรม/ที่พักเพื่อการท่องเที่ยว",
                                                                 shore_m=10))
