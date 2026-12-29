"""Owner 29 Dec: «ปรับที่เลือก» left members failing though its own trial passed; the elevations of a house with a
porch and a car port lost the walls and columns behind them; ridge details on a one-slope roof."""
import copy

import pytest

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_drawings as D
from core import wanic_fail_view as FV
from core import wanic_house_gallery as G


def _house():
    d = G.house_data("WANICNSURVEY-MINIMAL-1-003")
    d["floors"][0]["rooms"].append(dict(id="cp", name="ที่จอดรถ", x=5.8, y=0.0, w=3.5, d=6.0))
    d["settings"].update(roof="shed", pitch=5)
    return d


@pytest.mark.parametrize("code", ["WANICNSURVEY-MINIMAL-1-042", "WANICNSURVEY-SHED-1-028"])
def test_one_press_of_the_fix_passes_as_its_trial_did(code):
    d = G.house_data(code, roof="mini3")
    d["province"] = "นครนายก"
    assert FV.failing(C.analyse(d))
    trial, rows = FV.proposals(d)
    keys = [r["key"] for r in rows if not r.get("manual") and not r.get("note")]
    assert len(keys) == len(set(keys))               # a mark once, with its last size
    assert not FV.failing(C.analyse(trial))
    FV.apply_chosen(d, trial, keys, rows)
    assert not FV.failing(C.analyse(d)) and d["combined_footings"] == trial["combined_footings"]
    assert not FV.proposals(d)[1]


def test_a_split_beam_mark_brings_its_spans():
    d = _house()
    E = B.elements(d)
    long_ = max((b for b in E["beams"] if b["level"] == 0), key=lambda b: abs(b["p1"][0] - b["p0"][0]))
    key = B.span_key(0, long_["p0"], long_["p1"])
    trial = copy.deepcopy(d)
    lib = B.library_of(d)
    trial["library"] = {"GB1": dict(lib["GB1"], bot="3-DB12"), "GB4": dict(lib["GB1"], bot="5-DB20")}
    trial["assign"] = {key: "GB4"}
    FV.apply_chosen(d, trial, ["GB1"])               # only the light one ticked: the heavy one comes with it
    assert d["assign"][key] == "GB4" and d["library"]["GB4"]["bot"] == "5-DB20"
    other = _house()
    FV.apply_chosen(other, trial, ["S1"])            # no beam ticked: the beams stay
    assert key not in (other.get("assign") or {})


def test_elevations_show_what_stands_behind_the_porch_and_the_car_port():
    E = B.elements(_house())
    names = {(0, -1): 2, (1, 0): 2, (0, 1): 2, (-1, 0): 2}
    for side, n in names.items():
        assert len(D._face_walls(E, 0, side)) == n, side
    front = D._open_frame(E, (0, -1), lambda x, y: x)
    cols = sorted(round((a + b) / 2, 1) for a, b, _z0, _z1 in front if b - a < 0.8)
    assert cols == [0.0, 3.0, 5.8, 9.3]
    assert D._ext_walls(E, 0, (1, 0)) == []          # what the right side showed before: nothing


def test_a_one_slope_roof_has_no_ridge_details():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])

    def texts(d):
        return " ".join(str(it) for s in D.build_set(d, {"title": "x"}) for it in s.items if it[0] == "text")
    t = texts(_house())
    assert "รูปโครงถักหลังคา" not in t and "เหล็กหางปลาขนาด" not in t and "แปลนโครงหลังคา" in t
    assert "= ±0.00 ม. (ต่ำกว่า" not in t and "−0.05 ม. (ต่ำกว่า" in t
