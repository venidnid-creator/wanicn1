# SPDX-License-Identifier: GPL-3.0-or-later
"""ค5 (owner 3 Dec «ไม่ยกเลิกงาน 5 งานถนน»): AASHTO 1993 check beside AI 1970 / Road Note 29."""
from core import wanic_aashto as A


def test_flexible_matches_the_guides_example():
    assert abs(A.sn_required(5e6, 5000, 95, 0.35, 1.9) - 5.0) < 0.05


def test_rigid_matches_the_guides_example():
    assert abs(A.d_required(5.1e6, 72, 5e6, 650, 3.2, 1.0, 95, 0.29, 4.2, 2.5) - 10.0) < 0.35


def test_layers_carry_the_sn_and_more_traffic_needs_more():
    a = A.design_flexible(A.FlexInput(w18=1e6, cbr=5))
    b = A.design_flexible(A.FlexInput(w18=2e7, cbr=5))
    assert a.ok() and b.ok() and b.sn3 > a.sn3 and b.layers[0][1] >= a.layers[0][1]
    r1 = A.design_rigid(A.RigidInput(w18=1e6, cbr=5))
    r2 = A.design_rigid(A.RigidInput(w18=2e7, cbr=5))
    assert r2.d_in > r1.d_in
    html = A.report(b, r2, "ทดสอบ", [("ความหนาผิว", "5 ซม.", "10 ซม.")])
    assert "AASHTO" in html and "ผ่าน" in html
