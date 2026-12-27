"""ส่งออก STAAD.Pro — the frame, the loads and the owner's DEFINE LOAD combinations."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from core import wanic_building as B  # noqa: E402
from core import wanic_rc as R  # noqa: E402
from core import wanic_staad as S  # noqa: E402


def _data(eq=True):
    QApplication.instance() or QApplication([])
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    d["province"] = "เชียงใหม่"
    d["lateral"] = {"eq_on": eq}
    return d


def test_std_file_is_complete(tmp_path):
    d = _data()
    t = S.write(d, str(tmp_path / "f.std"))
    assert (tmp_path / "f.std").read_text(encoding="utf-8") == t
    m = S.model(d)
    nj = len(m["joints"])
    # every member joins two joints that exist; the beams split at the columns (3 + 2 per line … )
    inc = re.findall(r"^(\d+) (\d+) (\d+);$", t.split("MEMBER INCIDENCES")[1].split("DEFINE MATERIAL")[0], re.M)
    assert len(inc) == len(m["members"]) and all(1 <= int(a) <= nj and 1 <= int(b) <= nj for _i, a, b in inc)
    assert sum(1 for x in m["members"] if x["kind"] == "beam") >= 2 * 3 * 2 + 2 * 3 * 3
    assert "SUPPORTS" in t and " FIXED" in t
    # all the owner's combinations, by number
    for num, _t, _p in S.COMBOS:
        assert f"LOAD {num} " in t
    assert t.count("REPEAT LOAD") == 43
    assert "LOAD 110 " not in t                     # 0.75E without the 0.7 (review 27 Dec)
    assert "LOAD 118 1.0DL+0.75LL+0.525S(+X)+0.1575S(+Z)\nREPEAT LOAD\n1 1 2 0.75 3 0.525 5 0.1575 " in t
    # loads: dead on the beams, wind and seismic at the floor joints
    dl = t.split("TITLE DL")[1].split("LOAD 2 ")[0]
    assert "SELFWEIGHT Y -1" in dl and "UNI GY -" in dl
    assert "FX " in t.split("TITLE WL(+X)")[1].split("*")[0]
    assert "FX " in t.split("TITLE SEISMIC +X")[1].split("*")[0]
    assert "CODE ACI 2005" in t and t.rstrip().endswith("FINISH")


def test_wind_shares_add_up_to_the_level_force():
    from core import wanic_lateral as LT
    d = _data(eq=False)
    t = S.write(d)
    F = LT.analyse(d)["wind"]["X"]["F"]
    blk = t.split("TITLE WL(+X)")[1].split("*")[0]
    tot = sum(float(v) for v in re.findall(r"FX (-?[\d.]+)", blk))
    assert abs(tot - sum(F)) < 0.05 * len(F) + 1e-6
