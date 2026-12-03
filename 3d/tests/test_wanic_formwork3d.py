"""Owner, 3 Dec: «ผมต้องการเลเยอร์มีไม้แบบแสดงด้วย คิดเป็น ตร.ม. และคิดไม้คร่าว ตะปู ฯลฯ ตามหลักเกณฑ์ราคากลาง»."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_building as B  # noqa: E402
from core import wanic_formwork3d as F  # noqa: E402
from core import wanic_quantities as Q  # noqa: E402
from core import wanic_rc as R  # noqa: E402


def test_the_formwork_in_the_model_is_the_formwork_in_the_bill():
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    q = F.quantities(d)
    bill = Q.compute(d)
    boq = sum(ln["qty"] for ln in bill["lines"] if ln["desc"].startswith("ไม้แบบหล่อคอนกรีต"))
    assert abs(q["area"] - boq) < 0.05
    mats = {n: v for n, v, _u in q["materials"]}
    assert abs(mats["ไม้อัดดำ หนา 20 มม."] - 0.133 * q["area"]) < 1e-6
    assert abs(mats["ตะปูตอกไม้ 3\""] - 0.25 * q["area"]) < 1e-6
    rows = [ln for ln in bill["lines"] if ln["desc"].startswith("วัสดุไม้แบบ")]
    assert len(rows) == 3 and all(not ln.get("total") for ln in rows)     # shown, not priced twice
    assert q["props"] > 0


def test_the_formwork_groups_are_on_their_own_layer():
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 1)
    gs = F.groups(d)
    assert {((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") for g in gs} == {"form_ply", "form_batten", "form_prop"}
    assert all(g.layer == "ไม้แบบ" for g in gs)
