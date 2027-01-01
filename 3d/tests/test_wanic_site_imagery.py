"""Owner 31 Dec: «เมื่อมีโฉนดหรือหลักฐานที่ดิน ให้นำภาพมาวางในรัศมี 50 เมตร และให้สร้างถนนตามแนวภาพ … ภาพใน
ผังบริเวณจะได้ตรงกับพื้นที่จริง» — the picture at the pegs' place in the model and in the site plan, the road
from the line drawn on it, the key map from the real street map."""
import base64
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _fake(url, timeout):
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QColor, QImage
    x = int(url.rsplit("/", 1)[1])
    im = QImage(256, 256, QImage.Format_RGB32)
    im.fill(QColor(60, (x * 7) % 256, 90))
    b = QBuffer()
    b.open(QBuffer.WriteOnly)
    im.save(b, "PNG")
    return bytes(b.data())


def _pegs():
    from core import wanic_survey as S
    u = S.to_utm(7.912345, 98.354321, "WGS84")
    E0, N0 = u["E"], u["N"]
    return [("หมุด 1", E0, N0), ("หมุด 2", E0 + 40, N0), ("หมุด 3", E0 + 40, N0 + 30), ("หมุด 4", E0, N0 + 30)]


def test_the_picture_covers_the_parcel_and_50_m_round_it():
    _app()
    from core import wanic_site_imagery as SIM
    pegs = _pegs()
    pic = SIM.picture(pegs, 47, "WGS84", 50.0, "esri", _fake)
    (x0, y0), (x1, _), (_, y1), _ = pic["corners"]
    E0, N0 = pegs[0][1], pegs[0][2]
    assert x0 <= E0 - 49 and y0 <= N0 - 49 and x1 >= E0 + 40 + 49 and y1 >= N0 + 30 + 49
    assert pic["zoom"] == 20 and pic["w"] > 0 and pic["png"][:4] == b"\x89PNG"


def test_the_road_strip_and_the_edge_it_fronts():
    from core import wanic_site_imagery as SIM
    ring = SIM.road_strip([(0, -5), (40, -5)], 6.0)
    ys = sorted({round(p[1], 6) for p in ring})
    assert ys == [-8.0, -2.0]
    lot = [(0, 0), (40, 0), (40, 30), (0, 30)]
    assert SIM.nearest_edge(lot, [(0, -5), (40, -5)]) == 0
    assert SIM.nearest_edge(lot, [(45, -10), (45, 40)]) == 1


def test_the_panel_puts_the_picture_under_the_pegs_and_makes_the_road():
    _app()
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    img, rec, st = sp.landdoc_imagery(_fake)
    assert os.path.exists(img.path) and img.layer == "ภาพดาวเทียม"
    o, u_, v_ = img.origin, img.u, img.v                 # the model's 0,0 (peg A) inside the picture
    assert o.x() < 0 < o.x() + u_.x() and o.y() < 0 < o.y() + v_.y()
    assert u_.x() > 120 and v_.y() > 110                 # 40 × 30 m and 50 m all round
    assert rec["corners"] and st and sp.ld_doc.get("site_imagery")
    g, roads = sp.landdoc_road([(-10, -5, 0), (60, -5, 0)])
    assert g.ext["wanic_site_road"]["w"] == 6.0 and roads[-1]["name"] == "ถนนสาธารณะ"
    # owner 1 Jan: split at the boundary — the part in the parcel and the part outside, 70 m together
    parts = sp._road_parts[id(g)]
    assert abs(sum(x.ext["wanic_site_road"]["length"] for x in parts) - 70.0) < 1e-6


def test_the_site_plan_has_the_picture_the_road_and_the_real_key_map():
    _app()
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QColor, QImage
    from core import wanic_building as B
    from core import wanic_drawings as D
    im = QImage(64, 48, QImage.Format_RGB32)
    im.fill(QColor("#557744"))
    b = QBuffer()
    b.open(QBuffer.WriteOnly)
    im.save(b, "PNG")
    png = base64.b64encode(bytes(b.data())).decode()
    E0, N0 = 428830.0, 874662.0
    pegs = [("ส.1", E0, N0), ("ส.2", E0 + 40, N0), ("ส.3", E0 + 40, N0 + 30), ("ส.4", E0, N0 + 30)]
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4)]
    box = [[E0 - 50, N0 - 50], [E0 + 90, N0 - 50], [E0 + 90, N0 + 80], [E0 - 50, N0 + 80]]
    d["drawing_info"] = {"site_lot": {"pts": [[e, n] for _, e, n in pegs], "names": [p[0] for p in pegs],
                                      "origin": [E0 + 10, N0 + 10], "rot": 15.0, "road_edge": 0, "road_w": 6.0},
                         "site_imagery": {"png": png, "corners": box},
                         "site_streetmap": {"png": png, "corners": box},
                         "site_roads": [{"pts": [[E0 - 20, N0 - 5], [E0 + 60, N0 - 5]], "w": 8.0, "name": "ซอยทดสอบ"}]}
    sheets = D.build_set(d, {"project": "t"}, ("A",))
    sh = next(s for s in sheets if s.title.startswith("ผังบริเวณ"))
    t = " ".join(sh.texts())
    assert sum(1 for it in sh.items if it[0] == "image") >= 2      # the picture and the key map
    assert "ซอยทดสอบ กว้าง 8.00 ม." in t and "แผนที่ถนนจริง" in t
    assert "ถนนสาธารณะ กว้าง" not in t                             # the sketch road gives way to the real one
