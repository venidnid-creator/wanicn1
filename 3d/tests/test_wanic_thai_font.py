"""Every drawing view draws Thai in the family the calc book picks (an installed one), not a list that can fall
through to a font with no Thai letters (Cambria on the Windows runner, 24 Dec)."""
import importlib

import pytest

pytest.importorskip("PySide6")


@pytest.mark.parametrize("name", ["truss", "flatslab", "grid", "lateral", "purlin"])
def test_each_view_uses_the_installed_thai_family(name):
    from core import wanic_calc_book as CB
    fam = CB.thai_family()
    if fam is None:
        pytest.skip("no Thai family installed here")
    v = importlib.import_module(f"core.wanic_{name}_view")
    assert v._font(20).family() == fam
