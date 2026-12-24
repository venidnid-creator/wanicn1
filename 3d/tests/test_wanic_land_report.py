# SPDX-License-Identifier: GPL-3.0-or-later
"""รายงานแปลงที่ดิน: a tilted plane, a pyramid and an L-shaped parcel whose figures are known beforehand."""
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_land_report as L


def plane(x, y):
    return 100 + .03 * x - .04 * y                      # 5 % down towards −0.03, +0.04: azimuth 323.13°


def lot(ring, f=plane, E0=600000, N0=1500000):
    return [(f"P{i}", N0 + y, E0 + x, f(x, y)) for i, (x, y) in enumerate(ring, 1)]


RECT = [(0, 0), (40, 0), (40, 80), (0, 80)]
ELL = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]


def test_a_tilted_plane():
    a = L.analyse(lot(RECT), [("s", 1500040, 600020, plane(20, 40))])
    assert a.area == pytest.approx(3200) and a.perimeter == pytest.approx(240)
    assert a.slope_mean == pytest.approx(5) and a.slope_max == pytest.approx(5) and a.trend[0] == pytest.approx(5)
    assert a.trend[1] == pytest.approx(math.degrees(math.atan2(-.03, .04)) % 360) and L.compass(a.trend[1]) == "ตะวันตกเฉียงเหนือ"
    assert a.zmean == pytest.approx(plane(20, 40)) and a.zmax[0] == pytest.approx(101.2) and a.zmin[0] == pytest.approx(96.8)
    assert sum(a.slopes) == pytest.approx(3200) and sum(a.aspects) + a.flat == pytest.approx(3200)
    assert [s["faces"] for s in a.sides] == ["ใต้", "ตะวันออก", "เหนือ", "ตะวันตก"]
    b = L.analyse(lot(RECT[::-1]))                       # the other way round: the same ground, the same faces
    assert sorted(s["faces"] for s in b.sides) == sorted(s["faces"] for s in a.sides) and b.area == pytest.approx(a.area)


def test_the_l_shaped_parcel_counts_only_its_own_ground():
    a = L.analyse(lot(ELL))
    assert a.area == pytest.approx(60 * 20 + 20 * 30) and sum(p.area for p in a.pieces) == pytest.approx(1800)
    assert a.zmean == pytest.approx((1200 * plane(30, 10) + 600 * plane(10, 35)) / 1800)
    for step, segs in ((.5, L.contours(a, .5)),):
        for level, lines in segs.items():
            for p, q in lines:
                assert plane(*p) == pytest.approx(level, abs=1e-6) and plane(*q) == pytest.approx(level, abs=1e-6)
                m = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                assert not (m[0] > 20.01 and m[1] > 20.01)


def test_cut_and_fill():
    a = L.analyse(lot(RECT))
    w = L.earthwork(a, 101.2)
    assert w["cut"] == pytest.approx(0, abs=1e-6) and w["fill"] == pytest.approx(3200 * (101.2 - a.zmean))
    m = L.earthwork(a, a.zmean)
    assert m["cut"] == pytest.approx(m["fill"]) and m["cut"] > 0
    # a pyramid 6 m high on a 20 m square: V = A h / 3, and above half its height one eighth of it
    base = [(0, 0), (20, 0), (20, 20), (0, 20)]
    p = L.analyse(lot(base, lambda x, y: 0.0), [("top", 1500010, 600010, 6)])
    assert L.earthwork(p, 0)["cut"] == pytest.approx(800) and L.earthwork(p, 3)["cut"] == pytest.approx(100)
    assert p.slope_mean == pytest.approx(60) and p.aspects[0] == pytest.approx(100) and p.trend[0] == pytest.approx(0, abs=1e-6)


def test_sections_heights_and_position():
    a = L.analyse(lot(RECT))
    s = L.section(a, 0)
    assert s["length"] == pytest.approx(80) and s["line"][0][1] == pytest.approx(plane(20, 0)) and s["line"][-1][1] == pytest.approx(plane(20, 80))
    e = L.section(L.analyse(lot(ELL)), 45)
    assert any(z is None for _d, z in e["line"]) or e["length"] < 60
    p = L.position(a, 47)
    assert 13 < p["mid"][0] < 14 and 99 < p["mid"][1] < 101 and p["ground_area"] == pytest.approx(3200 / p["k"] ** 2)
    assert L.position(a, None) is None
    with pytest.raises(ValueError):
        L.position(L.analyse(lot(RECT, E0=1000, N0=1000)), 47)


def test_what_it_refuses_and_what_it_says():
    for bad in (lot(RECT[:2]), lot([(0, 0), (40, 80), (40, 0), (0, 80)]), lot([(0, 0), (0, 0), (40, 0), (40, 80)]),
                lot([(0, 0), (10, 0), (20, 0)])):
        with pytest.raises(ValueError):
            L.analyse(bad)
    a = L.analyse([(*c, "ทางสาธารณะ") for c in lot(RECT)])
    t = dict(L.findings(a, 3300, 102.0))
    assert "ตะวันตกเฉียงเหนือ" in t["ทิศทางน้ำ"] and "น้อยกว่าเอกสาร 25.0" in t["เนื้อที่เทียบเอกสารสิทธิ"] and "สำนักงานที่ดิน" in t["เนื้อที่เทียบเอกสารสิทธิ"]
    assert "ต่ำกว่าถนน" in t["ระดับเทียบถนน"] and "ทางสาธารณะ" in t["การวางตัวของแปลง"]


def test_long_sides_without_heights_are_named_and_slivers_do_not_set_the_steepest():
    a = L.analyse(lot(RECT))
    assert a.bare == ["P2–P3", "P4–P1"]                  # the two 80 m sides
    corners, spots, _i = L.example()
    b = L.analyse(corners, spots)
    rim = [(p[0] + (q[0] - p[0]) * k / 50, p[1] + (q[1] - p[1]) * k / 50) for p, q in zip(b.ring, b.ring[1:] + b.ring[:1]) for k in range(50)]
    z = L.ground(b, rim)                                 # no notches in the edge of the 3D picture
    assert abs(z - [*z[1:], z[0]]).max() < .25
    assert not b.bare and b.slope_max < 20
    c = L.analyse([(n, N, E, Z + (1 if n == "B4" else 0), t) for n, N, E, Z, t in corners], spots[:90])
    assert c.bare


def test_corners_without_a_height_take_it_from_the_points_round_them():
    pts = lot([(-10, -10), (60, -10), (60, 100), (-10, 100)])
    blank = [(n, N, E, None) for n, N, E, _z in lot(RECT)]
    got, names = L.fill_heights(blank, pts)
    assert [c[3] for c in got] == pytest.approx([plane(*p) for p in RECT]) and len(names) == 4
    with pytest.raises(ValueError):
        L.fill_heights(blank, pts[:2])


def _png(colour="#88aa66"):
    from PySide6.QtCore import QBuffer, QByteArray
    from PySide6.QtGui import QColor, QImage
    img = QImage(256, 256, QImage.Format_RGB32)
    img.fill(QColor(colour))
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def test_the_pdf_and_the_satellite_pictures(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_land_report_pdf as P
    corners, spots, info = L.example()
    land = L.analyse(corners, spots)
    tile = _png()
    maps = P.satellite(land, 47, opener=lambda url, timeout: tile)
    assert len(maps) == 2 and all(0 < a < 1 and 0 < b < 1 for m in maps for a, b in m[2])

    def broken(url, timeout):
        raise OSError("no network")
    assert P.satellite(land, 47, opener=broken) == [] and P.satellite(land, None) == []
    info.update(engineer="ผู้สำรวจ", qualification="วิศวกรสำรวจ")
    full = P.write(tmp_path / "a.pdf", land, info, zone=47, deed=8840, road=314.2, maps=maps, photos=[(maps[0][1], "ก")] * 5, services=P.SERVICES)
    plain = P.write(tmp_path / "b.pdf", land, {"engineer": "ผู้สำรวจ"})
    assert full == plain + 3 and (tmp_path / "a.pdf").read_bytes()[:4] == b"%PDF"
    # a flat triangle: nothing to contour, no direction of fall
    P.write(tmp_path / "c.pdf", L.analyse(lot([(0, 0), (30, 0), (0, 20)], lambda x, y: 5.0)), {"engineer": "ผู้สำรวจ"})


def test_the_tab(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path))
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    with pytest.raises(ValueError):
        p.land()
    p.lr_example()
    assert "เนื้อที่เทียบเอกสารสิทธิ" in p.lr_out.toPlainText()
    monkeypatch.setattr(p, "_lr_satellite", lambda *a: pytest.fail("an invented place must not be asked for on the map"))
    assert p.save_land(str(tmp_path / "r.pdf")) >= 9
    p.lr_save_job(str(tmp_path / "j.json"))
    q = SurveyPanel()
    q.lr_open_job(str(tmp_path / "j.json"))
    assert q.lr_job() == p.lr_job()
    q.lr_from_area()
    assert not q._lr_sample and q._lr_corner_rows()[1][1][:3] == ["ข", "0", "40"]
    q.lr_deed.setText("5 ไร่")
    with pytest.raises(ValueError):
        q._lr_values()
