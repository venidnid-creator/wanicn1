# SPDX-License-Identifier: GPL-3.0-or-later
"""ขนาดที่แบบไม่ได้เขียนเป็นตัวเลข — ประมาณให้ใกล้เคียง (owner, 3 Dec)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import wanic_building as B  # noqa: E402
from core import wanic_estimate as ES  # noqa: E402
from core import wanic_import_fill as IF  # noqa: E402
from core import wanic_rc as R  # noqa: E402


def _house():
    d = B.default_data()
    R.apply_grid(d, [4.9, 4.9], [4.9, 2.0], 2)
    return d


def test_rules_of_thumb():
    assert ES.column_size(2, 4.0) == 0.20 and ES.column_size(3, 4.0) == 0.25 and ES.column_size(2, 8.0) == 0.40
    assert ES.beam_size(4.0) == (0.20, 0.40) and ES.beam_size(6.0) == (0.20, 0.5)
    assert ES.slab_t(3.0) == 0.10 and ES.slab_t(4.2) == 0.12
    assert ES.footing_t(1.5) == 0.30


def test_estimates_what_was_not_read_and_keeps_what_was():
    d = _house()
    lines = ES.estimate_missing(d, found={"col"})
    assert lines and not any(ln.startswith("เสา C1") for ln in lines)
    assert any("พื้นหนา" in ln for ln in lines)
    every = ES.estimate_missing(_house())
    assert any(ln.startswith("เสา C1") for ln in every)
    msg = IF.report([{"kind": "estimate", "floor": None, "what": "x", "detail": lines[0], "style": None}])
    assert "ประมาณ" in msg
