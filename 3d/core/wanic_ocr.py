# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""อ่านตัวอักษรที่เขียนเป็นเส้น (OCR) — many drawings are printed from CAD with every letter and digit
drawn as lines (no text in the PDF at all), so the sheet numbers, scales, marks and sizes can only be read
off the picture of the page. RapidOCR (ONNX, offline, bundled) reads the Latin letters and digits the
structural values are written in («F1.30x1.30», «B2», «S-02», «1:100», «Fc' = 210»); Thai words are not
read (they are not needed for the values).

Everything is optional: :func:`available` is False when the engine is not installed and the callers fall
back to what they had. Tokens are ``(x0, y0, x1, y1, text, confidence)`` in the page's points as shown
(rotated pages upright), the same frame as ``pymupdf.Page.get_text`` boxes × the rotation matrix.
"""
from __future__ import annotations

_ENGINE = None


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:                                    # noqa: BLE001 - any import failure: no OCR
        return False


def _engine():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _ENGINE = RapidOCR()
    return _ENGINE


def page_tokens(path: str, index: int, zoom: float = 3.0, clip=None) -> list:
    """The text on page ``index`` read from its picture; ``clip`` (x0, y0, x1, y1 in shown points)
    reads a part only (the title block)."""
    import numpy as np
    import pymupdf
    with pymupdf.open(path) as doc:
        pix = doc[index].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))     # rendered upright, as shown
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    ox = oy = 0.0
    if clip is not None:
        x0, y0, x1, y1 = (int(round(v * zoom)) for v in clip)
        img = img[max(0, y0):max(0, y1), max(0, x0):max(0, x1)]
        ox, oy = float(clip[0]), float(clip[1])
        if img.size == 0:
            return []
    img = img[:, :, ::-1].copy()                         # RGB → BGR (the engine's order)
    res, _t = _engine()(img)
    out = []
    for box, text, conf in res or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        try:
            c = float(conf)
        except (TypeError, ValueError):
            c = 0.0
        out.append((ox + min(xs) / zoom, oy + min(ys) / zoom, ox + max(xs) / zoom, oy + max(ys) / zoom,
                    str(text).strip(), c))
    return out


def title_tokens(path: str, index: int) -> list:
    """The title block only (the right-hand strip and the bottom band, where the sheet number and the
    scale are): a quick read to tell the sheets apart."""
    import pymupdf
    with pymupdf.open(path) as doc:
        w, h = doc[index].rect.width, doc[index].rect.height    # .rect is the page as shown
    out = page_tokens(path, index, 2.5, (w * 0.84, 0.0, w, h))
    out += page_tokens(path, index, 2.5, (0.0, h * 0.86, w * 0.84, h))
    return out
