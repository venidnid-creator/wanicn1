# SPDX-License-Identifier: GPL-3.0-or-later
"""ค5 (owner 3 Dec, THAI-SLOPE step): embankment slope stability by the method of slices."""
from core import wanic_slope as S


def test_undrained_slope_matches_taylors_chart():
    # φ = 0, slope 26.6°, deep base: stability number 5.53 → FS = c·Ns/(γH) = 1.229
    i = S.SlopeInput(H=5, b=30, n=2, D=15, fill=S.Soil("f", 18, 20, 0), found=S.Soil("g", 18, 20, 0), q=0)
    r = S.analyse(i)
    assert abs(r.fs("bishop") - 1.229) < 0.03


def test_dry_sand_slope_matches_the_infinite_slope():
    i = S.SlopeInput(H=5, b=30, n=2, D=0, fill=S.Soil("f", 18, 0, 30), found=S.Soil("g", 18, 0, 30), q=0)
    r = S.analyse(i)
    assert abs(r.fs("bishop") - 0.5774 / 0.5) < 0.02 and abs(r.fs("ordinary") - 1.155) < 0.02


def test_bishop_not_below_ordinary_water_lowers_fs_and_report_reads():
    dry = S.analyse(S.SlopeInput())
    wet = S.analyse(S.SlopeInput(zw=0.5))
    assert dry.fs("bishop") >= dry.fs("ordinary") - 1e-6
    assert wet.fs("bishop") < dry.fs("bishop")
    html = S.report(dry, "ทดสอบ")
    assert "Bishop" in html and "ผ่าน" in html


def test_a_failing_slope_gets_a_flatter_slope_that_passes():
    i = S.SlopeInput(H=6, n=1.0, fill=S.Soil("f", 19, 5, 22), found=S.Soil("g", 18, 25, 10), D=4)
    r = S.analyse(i)
    assert not r.ok()
    n = S.suggest_n(i)
    assert n and n > 1.0
    from dataclasses import replace
    assert S.analyse(replace(i, n=n)).ok()
