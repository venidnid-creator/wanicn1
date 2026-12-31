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
    plan = next(d for d in docs if d["id"] == "ผังเมืองรวมจังหวัดภูเก็ต พ.ศ. 2554")
    # past its 5 years, but in force by the DPT's national plan database (24 Nov 2019) → section 111 of the 2562 Act
    assert plan["state"] == "ใช้บังคับ" and "มาตรา 111" in plan["note"]
    env = next(d for d in docs if d["kind"] == "เขตคุ้มครองสิ่งแวดล้อม")
    assert env["state"] == "ใช้บังคับ" and env["cancels"]


def test_plan_colours_and_rules_from_the_regulation(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    zs = Z.plan_zones("ภูเก็ต")
    colours = [z["colour"] for z in zs]
    for c in ("สีเหลือง", "สีส้ม", "สีแดง", "สีม่วง", "สีเขียว", "สีน้ำเงิน"):
        assert c in colours
    green = next(z for z in zs if z["colour"] == "สีเขียว")
    assert green["other_pct"] == 30 and "ฉบับที่ 4" in green["amended_by"] and any("อาคารอยู่อาศัยรวม" in p for p in green["prohibited"])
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


# --- notices from the internet / an imported PDF (owner 29 Dec) ---------------------------------------------------
_REG = """หน้า ๒๕
เล่ม ๑๒๘ ตอนที่ ๕๕ ก ราชกิจจานุเบกษา ๗ กรกฎาคม ๒๕๕๔
กฎกระทรวง
ให้ใช้บังคับผังเมืองรวมจังหวัดทดลอง
พ.ศ. ๒๕๕๔
ข้อ ๑ กฎกระทรวงนี้ให้ใช้บังคบได ั ้มีกําหนดห้าปี
ข้อ ๒ ให้ยกเลิกกฎกระทรวงให้ใช้บังคับผังเมืองรวมจังหวัดทดลอง พ.ศ. ๒๕๔๘
ข้อ ๙ การใช้ประโยชน์ที่ดิน
(๑) ที่ดินในบริเวณหมายเลข ๑.๑ ถึงหมายเลข ๑.๓ ที่กําหนดไว้เป็นสีเหลือง ให้เป็นที่ดินประเภทที่อยู่อาศัยหนาแน่นน้อย
(๒) ที่ดินในบริเวณหมายเลข ๒.๑ ที่กําหนดไว้เป็นสีเขียว ให้เป็นที่ดินประเภทชนบทและเกษตรกรรม
ข้อ ๑๐ ที่ดินประเภทที่อยู่อาศัยหนาแน่นน้อย ให้ใช้ประโยชน์ที่ดินเพื่อการอยู่อาศัย เป็นส่วนใหญ่ การใช้ประโยชน์ที่ดินเพื่อกิจการอื่นให้ใช้ได้ไม่เกินร้อยละห้าของที่ดินประเภทนี้ ห้ามใช้ประโยชน์ที่ดินเพื่อกิจการตามที่กําหนดดังต่อไปนี้ (๑) โรงงานทุกจําพวก (๒) คลังน้ํามันเชื้อเพลิง
ข้อ ๑๑ ที่ดินประเภทชนบทและเกษตรกรรม ให้ใช้ประโยชน์ที่ดินเพื่อเกษตรกรรม เป็นส่วนใหญ่ ห้ามใช้ประโยชน์ที่ดินเพื่อกิจการตามที่กําหนดดังต่อไปนี้ (๑) โรงงานบางจําพวก
ให้ไว้ ณ วันที่ ๔ พฤษภาคม พ.ศ. ๒๕๕๔
"""


def test_a_regulation_read_from_its_text(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    info = Z.parse_notice(_REG)
    assert info["kind"] == "ผังเมืองรวม" and info["province"] == "ทดลอง"
    assert info["gazette"] == "เล่ม 128 ตอน 55 ก" and info["published"] == "2011-07-07"
    assert info["years"] == 5 and info["expires"] == "2016-07-07" and info["signed"] == "2011-05-04"
    assert info["cancels_words"]
    r = Z.import_notice("ทดลอง", text=_REG)
    assert len(r["zones"]) == 2 and not r["warn"]
    y = next(z for z in r["zones"] if z["colour"] == "สีเหลือง")
    assert y["other_pct"] == 5 and len(y["prohibited"]) == 2 and y["article"] == "ข้อ 10"
    assert [z["colour"] for z in Z.plan_zones("ทดลอง")] == ["สีเหลือง", "สีเขียว"]
    res = Z.check("ทดลอง", "สีเหลือง", "โรงงาน")
    assert any(s == "ห้าม" for s, _t in res)


def test_the_province_is_remembered_and_searched_weekly(tmp_path, monkeypatch):
    import json as _j
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    Z.set_province("ขอนแก่น")
    assert Z.chosen_province() == "ขอนแก่น" and Z.search_due("ขอนแก่น")
    page = {"result": {"total": 2, "data": [
        {"_id": "a1", "_source": {"data_doc_mainheading": "ผังเมืองรวมจังหวัดขอนแก่น", "meta_doc_file_path": "https://x/a.pdf",
                                  "meta_doc_created_datetime": "2025-03-01T00:00:00Z"}},
        {"_id": "b2", "_source": {"data_doc_mainheading": "คู่มือทั่วไป"}}]}}
    got = Z.search_online("ขอนแก่น", fetch=lambda url: _j.dumps(page).encode())
    assert [i["id"] for i in got["items"]] == ["a1"] and [i["id"] for i in got["new"]] == ["a1"]
    again = Z.search_online("ขอนแก่น", fetch=lambda url: _j.dumps(page).encode())
    assert again["new"] == [] and not Z.search_due("ขอนแก่น")
    off = Z.search_online("ขอนแก่น", fetch=lambda url: (_ for _ in ()).throw(OSError("offline")))
    assert off["error"] and off["items"] == []
    assert all(u.startswith("https://") for _l, u in Z.search_links("ขอนแก่น"))


def test_eight_provinces_2560():
    """The 2560 comprehensive plans of 8 provinces (owner 30 Dec, yotathai «cityplan-8province»): shipped, read in both
    layouts (numbered areas, and the coded ช. 1 / ก. 1 types of Nong Khai and Rayong)."""
    from core import wanic_zoning as Z
    eight = ("กำแพงเพชร", "ตาก", "นครราชสีมา", "พระนครศรีอยุธยา", "ระยอง", "สุโขทัย", "สุราษฎร์ธานี", "หนองคาย")
    assert set(eight) <= set(Z.provinces())
    for p in eight:
        zs = Z.plan_zones(p)
        assert len(zs) >= 5 and all(z["colour"] and z["main_uses"] and z["article"] for z in zs), p
        assert all(len(x) <= 1500 for z in zs for x in z["prohibited"]), p
    nk = {z["areas"] for z in Z.plan_zones("หนองคาย")}
    assert {"ช. 1", "ช. 4", "ก. 1", "อก.", "ป."} <= nk
    assert {"ช. 1", "ช. 2"} <= {z["areas"] for z in Z.plan_zones("ระยอง")}
    r = Z.check("หนองคาย", "สีชมพู|ช. 2", "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)")
    assert "(ช. 2)" in r[0][1] and any("ข้อ 1 (4)" in t for _s, t in r)
    assert any(s == "ห้าม" for s, _t in Z.check("กำแพงเพชร", "สีชมพู", "โรงงาน"))
    assert any(s == "ได้" for s, _t in Z.check("นครราชสีมา", "สีชมพู", "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)"))


def test_plan_standard_2566():
    """มาตรฐานการวางและจัดทำผังเมืองรวม พ.ศ. 2566 (owner 30 Dec): the 24 classes with code and colour, and the
    FAR / BCR / OSR ranges of tables 3-3 to 3-7 — shown as the planners' standard beside the plan's own clause."""
    from core import wanic_zoning as Z
    d = Z._std2566()
    assert len(d["classes"]) == 24 and d["classes"][1][:2] == ["สีเหลือง", "ย."]
    y = Z.standard_2566("สีเหลือง")
    assert "รหัส ย." in y[0] and "FAR 1–3" in y[1] and "BCR ≤ 60" in y[1] and "OSR 10–40" in y[1]
    assert len(Z.standard_2566("สีแดง")) == 5 and Z.standard_2566("สีชมพู") == []
    assert "ไม่ใช่ข้อบังคับ" in y[-1]
    r = Z.check("นครราชสีมา", "สีเขียว", "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)")
    assert any("มาตรฐานการวางผังเมืองรวม 2566" in t for _s, t in r)


def test_new_provinces_31dec_and_two_plans_in_yala():
    """The owner's PDFs (31 Dec): ยะลา has two plans over different areas (เมืองยะลา 2554, เมืองเบตง 2553), each
    with its own colours; ตรัง (ห้วยยอด) and ประจวบคีรีขันธ์ have one; every colour names its article and source."""
    from core import wanic_zoning as Z
    assert {"ยะลา", "ตรัง", "ประจวบคีรีขันธ์"} <= set(Z.provinces())
    areas = Z.plan_areas("ยะลา")
    assert set(areas) == {"เมืองยะลา", "เมืองเบตง"}
    bt = Z.plan_zones("ยะลา", "เมืองเบตง")
    assert len(bt) == 10 and all("เบตง" in z["doc"] for z in bt)
    assert any(z["colour"] == "สีแดงและเส้นทแยงสีขาว" for z in bt)                 # only Betong has it
    assert not any(z["colour"] == "สีแดงและเส้นทแยงสีขาว" for z in Z.plan_zones("ยะลา", "เมืองยะลา"))
    orange = next(z for z in bt if z["colour"] == "สีส้ม")
    assert len(orange["prohibited"]) == 12 and orange["article"] == "ข้อ 8"     # «ท่ดีิน» read as ที่ดิน
    assert "ราชกิจจานุเบกษา เล่ม 128 ตอนที่ 9 ก หน้า 29" in orange["source"]
    res = Z.check("ยะลา", "สีส้ม", "โรงงาน", area="เมืองเบตง")
    assert any(s == "ห้าม" for s, _t in res)
    # in force by the DPT's national plan database (24 Nov 2019, the day before the 2562 Act) — section 111
    d = next(x for x in Z.documents("ตรัง") if "ห้วยยอด" in x["id"])
    assert d["state"] == "ใช้บังคับ" and "มาตรา 111" in d["note"] and "ฐานข้อมูลการผังเมืองแห่งชาติ" in d["note"]
    # เมืองยะลา: the 2559 plan replaced the 2554 one — its text not here yet, the old colours as a reference only
    old = next(x for x in Z.documents("ยะลา") if x["id"] == "ผังเมืองรวมเมืองยะลา พ.ศ. 2554")
    assert old["state"] == "ยกเลิก"
    zy = Z.plan_zones("ยะลา", "เมืองยะลา")
    assert zy and all(z.get("ref_only") for z in zy)
    assert any(s_ == "ตรวจ" and "อ้างอิงเท่านั้น" in t_ for s_, t_ in Z.check("ยะลา", "สีส้ม", "โรงงาน", area="เมืองยะลา"))
    assert not any(z.get("ref_only") for z in Z.plan_zones("ยะลา", "เมืองเบตง"))
    assert len(Z.plan_zones("ประจวบคีรีขันธ์")) == 11


def test_phuket_article_13_from_no4():
    """ภูเก็ต: ข้อ 13 (สีเขียวอ่อน) as ฉบับที่ 4 ข้อ 8 puts it — 14 prohibited uses; ฉบับที่ 2 kept as history."""
    from core import wanic_zoning as Z
    z = next(z for z in Z.plan_zones("ภูเก็ต") if z["colour"] == "สีเขียวอ่อน")
    assert len(z["prohibited"]) == 14 and "ฉบับที่ 4" in z["source"]
    assert any("ฉบับที่ 2" in d["id"] for d in Z.documents("ภูเก็ต"))


def test_phang_nga_plans_and_environment_notice():
    """พังงา (owner 31 Dec): the provincial plan 2560 and the community plan of โคกกลอย-ท้ายเหมือง 2566 (a Ministry of
    Interior notice under the 2562 Act, in place of the 2553 one); the environmental notice 2568 with its six areas drawn
    on its map — never guessed from the shore distance; its figures as printed (rooms ≤ 79, 12 / 16 m, 100 m → 6 m)."""
    from core import wanic_zoning as Z
    assert {"ชุมชนโคกกลอย-ท้ายเหมือง", "จังหวัดพังงา"} <= set(Z.plan_areas("พังงา"))
    kk = Z.plan_zones("พังงา", "ชุมชนโคกกลอย-ท้ายเหมือง")
    assert len(kk) == 12 and [z["no"] for z in kk] == list(range(1, 13))
    reform = next(z for z in kk if z["no"] == 5)
    assert reform["article"] == "ข้อ 12" and reform["other_pct"] is None      # «เท่านั้น»: no quota, no list
    eco = next(z for z in kk if z["no"] == 6)
    assert eco["article"] == "ข้อ 13" and eco["other_pct"] == 15
    old = next(d for d in Z.documents("พังงา") if "2553" in d["id"])
    assert old["state"] == "ยกเลิก"
    prov = Z.plan_zones("พังงา", "จังหวัดพังงา")
    assert len(prov) == 7 and prov[0]["colour"] == "สีชมพู"
    res = Z.check("พังงา", "สีชมพู", "โรงแรม", area="จังหวัดพังงา")
    txt = "\n".join(t for _s, t in res)
    assert "ข้อ 1 (4)" in txt and "6 บริเวณตามแผนที่ท้ายประกาศ" in txt
    assert "≤ 79 ห้อง สูง ≤ 12 ม." in txt and "สูง ≤ 6 ม." in txt
    assert Z.env_zone_of("พังงา", shore_m=30) is None                          # map areas: not from the shore distance
    env = next(d for d in Z.documents("พังงา") if d["kind"] == "เขตคุ้มครองสิ่งแวดล้อม")
    assert env["expires"] == "2030-03-27" and env["state"] == "ใช้บังคับ"


def test_other_uses_conditions_are_shown():
    """Review 31 Dec: a provincial plan sets the other uses as conditions, not a quota — shown in the check."""
    from core import wanic_zoning as Z
    txt = "\n".join(t for _s, t in Z.check("พังงา", "สีชมพู", "โรงแรม", area="จังหวัดพังงา"))
    assert "กิจการอื่น: ให้ดำเนินการหรือประกอบกิจการได้ในอาคารที่ไม่ใช่อาคารสูงหรืออาคารขนาดใหญ่" in txt
    assert "ร้อยละยี่สิบของแปลงที่ดิน" in txt
    txt = "\n".join(t for _s, t in Z.check("ตาก", "สีชมพู", "บ้านพักอาศัย"))
    assert "16เมตร" in txt or "16 เมตร" in txt
    assert not Z.other_rules("เพื่อกิจการอื่นให้ใช้ได้ไม่เกินร้อยละสิบของที่ดินประเภทนี้ในแต่ละบริเวณที่ดินประเภทนี้ห้าม")


def test_phang_nga_takua_pa_and_ko_yao_noi():
    """Owner 31 Dec: เมืองตะกั่วป่า 2567 (MoI notice, read from the page images — its text layer is unreadable) and
    ชุมชนเกาะยาวน้อย 2562; figures as printed: yellow 15 %, tourism zone 20 %, ≤ 7 m within 75 m of the shore."""
    from core import wanic_zoning as Z
    assert {"เมืองตะกั่วป่า", "ชุมชนเกาะยาวน้อย"} <= set(Z.plan_areas("พังงา"))
    tk = Z.plan_zones("พังงา", "เมืองตะกั่วป่า")
    assert len(tk) == 11 and [z["article"] for z in tk] == [f"ข้อ {n}" for n in range(9, 20)]
    assert [z["other_pct"] for z in tk[:6]] == [15, 30, 20, 15, None, 20]
    txt = "\n".join(t for _s, t in Z.check("พังงา", "สีเขียวมีกรอบและเส้นทแยงสีขาว", "โรงแรม", area="เมืองตะกั่วป่า"))
    assert "เงื่อนไข:" in txt and "สูง ≤ 7 ม." in txt and "225 ม." in txt
    res = Z.check("พังงา", "สีเหลือง", "สุสาน", area="เมืองตะกั่วป่า")
    assert any(s == "ห้าม" for s, _t in res)
    ky = Z.plan_zones("พังงา", "ชุมชนเกาะยาวน้อย")
    assert len(ky) == 11 and ky[0]["article"] == "ข้อ 6"
