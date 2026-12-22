"""owner 10 Dec «ชุดรายการคำนวณโครงสร้าง … แผ่นกราฟ ทั้งหมด ตามทฤษฎี … พฤติกรรมแรงแอกชั่น และ รีแอกชั่น»:
the action–reaction pages (free body with reactions, V, M, deflected shape) of the roof members and beams."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_calc as C  # noqa: E402
from core import wanic_calc_fbd as F  # noqa: E402


def _two_span():
    spans = [C.Span(L=4.0, w=1000.0), C.Span(L=3.0, w=800.0)]
    return C.solve_beam(spans)


def test_deflected_shape_rests_on_its_supports_and_sags_under_load():
    res = _two_span()
    v = F._deflected(res)
    for s in res.supports or [res.xs[0], res.xs[-1]]:
        i = min(range(len(res.xs)), key=lambda j: abs(res.xs[j] - s))
        assert abs(v[i]) < 0.01 * max(abs(t) for t in v)      # numerical integration, 1 %
    mid = min(range(len(res.xs)), key=lambda j: abs(res.xs[j] - 2.0))
    assert v[mid] < 0                                     # sags (up-positive)
    # equilibrium: the reactions carry the loads
    assert abs(sum(res.reactions) - F._loads_total(res)) < 1e-6 * F._loads_total(res)


def test_the_book_has_the_action_reaction_pages():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.0, d=4.0),
                               dict(id="r2", name="ห้องนั่งเล่น", x=4.0, y=0, w=4.0, d=4.0)]
    res = C.analyse(d)
    assert F._picks(res["members"], {"beam"}, 12)
    from core import wanic_calc_book as BK
    import tempfile
    import fitz
    with tempfile.TemporaryDirectory() as t:
        path = os.path.join(t, "b.pdf")
        BK.make_book(res, d, path, C.book_info(d))
        text = "".join(pg.get_text() for pg in fitz.open(path))
    assert "BeamFBD-1" in text and "ΣFy = 0" in text
