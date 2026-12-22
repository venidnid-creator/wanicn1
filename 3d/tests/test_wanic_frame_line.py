"""Plane-frame analysis of each grid line (owner 15 Dec, the real engineer set «ไม้ขาว» pp. 8–46)."""
import pytest


def _dorm():
    from core import wanic_building as B, wanic_rc as R
    d = B.default_data(); R.apply_grid(d, [4.0, 4.0, 4.0], [3.5, 1.5, 3.5], 3)
    for f in d["floors"]:
        f["rooms"] = [dict(name="ห้องนอน 1", x=0, y=0, w=4, d=3.5), dict(name="ห้องนอน 2", x=4, y=0, w=4, d=3.5),
                      dict(name="ห้องนอน 3", x=8, y=0, w=4, d=3.5), dict(name="ทางเดิน", x=0, y=3.5, w=12, d=1.5),
                      dict(name="ห้องนอน 4", x=0, y=5, w=4, d=3.5), dict(name="ห้องนอน 5", x=4, y=5, w=4, d=3.5),
                      dict(name="ห้องนอน 6", x=8, y=5, w=4, d=3.5)]
    return d


def test_fixed_end_forces_of_a_uniform_load():
    from core import wanic_frame_line as FL
    L, w = 4.0, 1000.0
    V1, M1, V2, M2 = FL._fef(L, [((k + 0.5) * L / 400, w * L / 400) for k in range(400)])
    assert V1 == pytest.approx(w * L / 2, rel=1e-6) and V2 == pytest.approx(w * L / 2, rel=1e-6)
    assert M1 == pytest.approx(w * L * L / 12, rel=1e-4) and M2 == pytest.approx(-w * L * L / 12, rel=1e-4)


def test_every_grid_line_frame_balances_and_agrees_with_the_beam_design():
    pytest.importorskip("numpy")
    from core import wanic_calc as C, wanic_frame_line as FL
    d = _dorm()
    d["calc"] = dict(d.get("calc") or {}, method="SDM")      # the factored case U4 against the beam design
    res = C.analyse(d)
    frames = FL.analyse(d, res)
    assert {f["frame"]["dir"] for f in frames} == {"X", "Y"}
    for f in frames:
        fr = f["frame"]
        load = sum(P for m in fr["members"] for _lo, _hi, sp in m["spans"] for _a, P in FL._point_loads(sp, 1, 1))
        load += sum(a + b for a, b in fr["joint_loads"].values())
        load += sum(Pd + Pl for m in fr["members"] for _a, Pd, Pl in m.get("extra", []))
        cases = {cid: sol for cid, _t, sol in f["cases"]}
        assert set(cases) == {"U1", "U2", "U3", "U4", "U5", "U6"}
        # ΣFz = 0 under DL + LL, ΣFx = 0 under the wind
        assert sum(r[1] for r in cases["U1"]["react"].values()) == pytest.approx(load, rel=1e-6)
        wind = sum(fr["wind"].values())
        assert -sum(r[0] for r in cases["U3"]["react"].values()) == pytest.approx(wind, rel=1e-6, abs=1e-6)
        assert FL.peak(cases["U4"])["N"] > 0                      # the columns in compression
    # the beam of the corridor line: the frame's moments within the beam design's envelope
    f = next(f for f in frames if f["frame"]["dir"] == "X" and abs(f["frame"]["line"] - 3.5) < 1e-6)
    sol = dict((c, s) for c, _t, s in f["cases"])["U4"]
    run = next(r for r in res["beam_runs"] if r["axis"] == "x" and abs(r["line"] - 3.5) < 1e-6 and r["level"] == 1)
    calc = res["beams"][run["name"]]
    lvl = [s for m, s in zip(f["frame"]["members"], sol["members"]) if m["kind"] == "beam"
           and abs(f["frame"]["nodes"][m["i"]][1] - 3.0) < 0.6]
    assert min(min(s["M"]) for s in lvl) >= calc.Mmin * 1.05
    assert max(max(s["M"]) for s in lvl) <= calc.Mmax * 1.05


def test_the_calc_book_prints_the_frame_pages(tmp_path):
    pytest.importorskip("numpy")
    from core import wanic_calc as C, wanic_frame_line as FL
    from core.wanic_calc_book import Book
    d = _dorm()
    bk = Book(tmp_path / "f.pdf", {"project": "t"})
    n = FL.pages(bk, d, C.analyse(d))
    bk.p.end()
    assert n == 1 + 2 * 3                                       # summary + 2 lines × the method's 3 cases
    assert "U5 = 1.05DL + 1.275LL + 1.6W" in [f"{c} = {t}" for c, t, *_r in FL.COMBOS["SDM"]]
