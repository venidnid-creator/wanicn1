"""The owner's gable set (3 bedrooms, 2 bathrooms) written to DXF: no two texts on top of each other — the
section's narrow rooms side by side (two bathrooms and a hall) stack their tags (30 Dec DXF review)."""
import io
import sys
import unicodedata
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])

ezdxf = pytest.importorskip("ezdxf")


def _boxes(msp):
    out = []
    for e in msp.query("TEXT"):
        t = e.dxf.text.strip()
        if not t or abs(e.dxf.get("rotation", 0) % 180) > 1:
            continue
        h = e.dxf.height
        w = 0.55 * h * sum(1 for ch in t if not unicodedata.combining(ch) and ch not in "ิีึืัุู่้๊๋็์ํำ")
        ha = e.dxf.get("halign", 0)
        if ha and e.dxf.hasattr("align_point"):
            ax, y = e.dxf.align_point.x, e.dxf.align_point.y
            x = ax - w if ha == 2 else ax - w / 2
        else:
            x, y = e.dxf.insert.x, e.dxf.insert.y
        out.append((x, y, x + w, y + h, t))
    return out


def test_gable_set_texts_clear():
    from core import wanic_house_gallery as HG, wanic_autodesign as AU, wanic_drawings as D
    d = HG.house_data("WANICNSURVEY-GABLE-1-012")
    d["province"] = "ภูเก็ต"
    AU.design(d)
    sh = D.build_set(d, {"project": "บ้านพักอาศัย3 นอน 2 น้ำ", "location": "จังหวัดภูเก็ต"})
    doc = ezdxf.read(io.StringIO(D.dxf_bytes(sh).decode("cp874", "replace")))
    bx = _boxes(doc.modelspace())
    cells = {}
    for i, b in enumerate(bx):
        cells.setdefault((int(b[0] // 50), int(b[1] // 50)), []).append(i)
    bad = []
    for ids in cells.values():
        for a in range(len(ids)):
            A = bx[ids[a]]
            for c in ids[a + 1:]:
                B = bx[c]
                ix = min(A[2], B[2]) - max(A[0], B[0])
                iy = min(A[3], B[3]) - max(A[1], B[1])
                if A[4] != B[4] and ix > 0.3 * min(A[2] - A[0], B[2] - B[0]) and iy > 0.5 * min(A[3] - A[1], B[3] - B[1]):
                    bad.append((A[4], B[4]))
    assert not bad, bad[:10]
