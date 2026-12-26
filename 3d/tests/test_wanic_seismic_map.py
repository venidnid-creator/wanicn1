"""Ss / S1 by district and the Bangkok basin — มยผ. 1301/1302-61 ฉบับปรับปรุงครั้งที่ 1 (owner 26 Dec: the
standard's PDF). Values checked against the printed pages: หน้าที่ 17 (พังงา, แพร่) and หน้าที่ 32 (ตาราง 1.4-4/5)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_seismic_map as SM
from core import wanic_lateral as L
from core import wanic_building as B
from core import wanic_rc as R


def test_the_table_reads_as_printed():
    d = SM.data()
    assert sum(len(v) for v in d["provinces"].values()) == 816 and len(d["provinces"]) == 70
    assert SM.ss_s1("พังงา", "ตะกั่วป่า")["Ss"] == 0.261 and SM.ss_s1("พังงา", "ตะกั่วป่า")["S1"] == 0.119
    assert (SM.ss_s1("แพร่", "วังชิ้น")["Ss"], SM.ss_s1("แพร่", "วังชิ้น")["S1"]) == (1.086, 0.275)
    assert SM.ss_s1("จ.กาญจนบุรี", "อ.ด่านมะขามเตี้ย")["Ss"] == 0.862
    mx = SM.ss_s1("พังงา")
    assert mx["how"] == "province max" and mx["Ss"] == 0.323 and mx["S1"] == 0.125
    assert SM.ss_s1("กรุงเทพมหานคร") is None                       # the basin is not in table 1.4-1


def test_the_basin_zones_and_spectrum():
    assert SM.basin_zone("กรุงเทพมหานคร") == 5 and SM.basin_zone("นนทบุรี") == 4
    assert SM.basin_zone("ชลบุรี", "เมืองชลบุรี") == 10 and SM.basin_zone("ชลบุรี", "ศรีราชา") == 0
    v = SM.basin_values(5, 5.0)
    assert (v["SDS"], v["SD1"]) == (0.191, 0.199)
    assert SM.basin_values(1, 2.5)["SDS"] == 0.451
    assert abs(SM.basin_sa(1, 0.75) - (0.360 + 0.181) / 2) < 1e-9


def _house(prov, place=""):
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 4.0], 2)
    d["province"] = prov
    if place:
        d["drawing_info"] = {"location": place}
    return d


def test_the_lateral_takes_the_district():
    p = L.params_of(_house("เชียงใหม่", "ต.ริมใต้ อ.แม่ริม จ.เชียงใหม่"))
    tab = SM.ss_s1("เชียงใหม่", "แม่ริม")
    assert p["eq_on"] and p["district"] == "แม่ริม" and (p["Ss"], p["S1"]) == (tab["Ss"], tab["S1"])
    assert not p["ss_assumed"] and p["ss_from"] == "district"
    p2 = L.params_of(_house("เชียงใหม่"))
    assert p2["ss_from"] == "province max" and p2["Ss"] == SM.ss_s1("เชียงใหม่")["Ss"]
    d = _house("พังงา")
    d["lateral"] = {"district": "คุระบุรี", "Ss": 0.9, "S1": 0.3}      # the table wins over stale boxes
    assert L.params_of(d)["Ss"] == 0.323
    d["lateral"] = {"Ss": 0.9, "S1": 0.3}                           # typed by the user: kept
    assert L.params_of(d)["Ss"] == 0.9 and L.params_of(d)["ss_from"] == "user"


def test_the_basin_spectrum_reaches_the_base_shear():
    d = _house("กรุงเทพมหานคร")
    p = L.params_of(d)
    assert p["basin_zone"] == 5
    dz = L.design_sds_sd1(p)
    assert (dz["SDS"], dz["SD1"], dz["damp"]) == (0.191, 0.199, 5.0)
    res = L.analyse(d)
    txt = str(res)
    assert "แอ่งกรุงเทพฯ โซน 5" in txt


def test_the_dialog_picks_the_district():
    from PySide6.QtWidgets import QApplication
    from core.wanic_lateral_view import LateralDialog
    QApplication.instance() or QApplication([])
    dlg = LateralDialog(None, _house("แพร่"))
    i = dlg.dist.findData("วังชิ้น")
    assert i > 0
    dlg.dist.setCurrentIndex(i)
    p = dlg.params()
    assert p["district"] == "วังชิ้น" and abs(p["Ss"] - 1.086) < 1e-9 and abs(p["S1"] - 0.275) < 1e-9
    assert not dlg.sp["Ss"].isEnabled()
    dlg.dist.setCurrentIndex(0)
    assert "Ss" not in dlg.params()
