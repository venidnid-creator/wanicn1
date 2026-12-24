"""Item 21 (owner's 1-storey Sukhothai set = HIP-1-069 with a 5° shed roof, read from his PDF): «แก้ไขให้ผ่าน»
leaves nothing failing. Before 24 Dec the footings' last mesh pass changed what stump PC2 carried after the
columns were sized, and PC2 was left at 1.018."""
import json
from pathlib import Path

from core import wanic_autodesign as AU, wanic_calc as C


def test_item21_passes_after_fix_to_pass_with_the_stumps_checked_after_the_mesh():
    d = json.loads((Path(__file__).parent / "data" / "item21_hip1069_shed.json").read_text(encoding="utf-8"))
    out = AU.design(d)
    assert not out["failing"], [m.name for m in out["failing"]]
    assert not [m.name for m in C.analyse(d)["members"] if not m.ok]
