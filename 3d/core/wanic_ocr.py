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


# ---- Thai (ข2, owner 3 Dec «อ่านภาษาไทย»): Tesseract with its Thai model — the room names ----------------
def _tesseract():
    """pytesseract pointed at the Tesseract bundled with the program (Windows: <app>/tesseract), else the
    one on the PATH; None when there is none with the Thai model."""
    import os
    import shutil
    import sys
    try:
        import pytesseract
    except Exception:                                    # noqa: BLE001 - no Thai OCR
        return None
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for d in (os.path.join(base, "tesseract"), os.path.join(os.path.dirname(sys.executable), "tesseract")):
        exe = os.path.join(d, "tesseract.exe" if os.name == "nt" else "tesseract")
        if os.path.isfile(exe):
            pytesseract.pytesseract.tesseract_cmd = exe
            if os.path.isdir(os.path.join(d, "tessdata")):
                os.environ["TESSDATA_PREFIX"] = os.path.join(d, "tessdata")
            break
    else:
        if not shutil.which("tesseract"):
            return None
    try:
        if "tha" not in pytesseract.get_languages(config=""):
            return None
    except Exception:                                    # noqa: BLE001 - the engine does not run
        return None
    return pytesseract


def thai_available() -> bool:
    return _tesseract() is not None


def thai_lines(path: str, index: int, clip=None, zoom: float = 3.0) -> list:
    """Thai (and Latin) lines on the page, read from its picture: (x0, y0, x1, y1, text, conf) in the
    page's points as shown. ``clip`` reads a part (the drawing without its title strip)."""
    import numpy as np
    import pymupdf
    pt = _tesseract()
    if pt is None:
        return []
    with pymupdf.open(path) as doc:
        pg = doc[index]
        rect = pymupdf.Rect(*clip) if clip is not None else pg.rect
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, clip=rect)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    d = pt.image_to_data(img, lang="tha+eng", config="--psm 11", output_type=pt.Output.DICT)
    lines: dict = {}
    for i, t in enumerate(d["text"]):
        try:
            c = float(d["conf"][i])
        except (TypeError, ValueError):
            c = -1.0
        if t.strip() and c >= 30:
            lines.setdefault((d["block_num"][i], d["par_num"][i], d["line_num"][i]), []).append(i)
    out = []
    for ix in lines.values():
        x0 = min(d["left"][i] for i in ix)
        y0 = min(d["top"][i] for i in ix)
        x1 = max(d["left"][i] + d["width"][i] for i in ix)
        y1 = max(d["top"][i] + d["height"][i] for i in ix)
        out.append((rect.x0 + x0 / zoom, rect.y0 + y0 / zoom, rect.x0 + x1 / zoom, rect.y0 + y1 / zoom,
                    "".join(d["text"][i] for i in ix).strip(),
                    sum(float(d["conf"][i]) for i in ix) / len(ix)))
    return out
