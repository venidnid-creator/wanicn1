# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Build the zone look-up rasters from the maps at the end of a notice (owner 30 Dec: «ทำข้อมูลแม่แบบ … เมื่อนำเข้าโฉนด
ที่ดินหรือแปลงที่ดินจะได้มีข้อมูลเบื้องต้น»).

The maps in the gazette PDFs are vector drawings with a UTM grid (zone 47 N) ticked on the frame. Each map is rendered
here at ``PX`` metres a pixel without anti-aliasing, every pixel is matched to a legend colour, the inset maps (another
scale) are blanked, and the hatched classes (a colour with white or light-brown stripes) are told apart from the plain
ones by the stripe density around each pixel. The result is ``resources/standards/zoning_map_<province>.npz``: one
uint8 class raster per map, with its origin, pixel size and class table — read by core.wanic_zoning.locate().

Run (developer only — needs PyMuPDF; the program itself reads the .npz with NumPy):

    python3 -I tools/zoning_map_build.py ภูเก็ต <env-notice.pdf> <plan-amendment.pdf>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

PX = 10.0          # metres a pixel

# ---- Phuket ---------------------------------------------------------------------------------------------------------
# Each map: page (0-based), the frame (pt), the grid (x_pt → E, y_pt → N, metres per pt), the legend colours, the insets.
PHUKET = {
    "env": {
        "doc": "เขตคุ้มครองสิ่งแวดล้อมภูเก็ต พ.ศ. 2567",
        "title": "แผนที่ท้ายประกาศกระทรวงทรัพยากรธรรมชาติและสิ่งแวดล้อม เรื่อง กำหนดเขตพื้นที่และมาตรการคุ้มครอง"
                 "สิ่งแวดล้อมในบริเวณพื้นที่จังหวัดภูเก็ต พ.ศ. 2567 (มาตราส่วน 1:50,000)",
        "page": 21,
        "frame": (85.25, 510.2, 1615.9, 3542.15),
        # ticks: x 250.4 / 817.4 / 1384.3 = E 420000 / 430000 / 440000; y 930.4 … 3198.0 = N 900000 … 860000
        "grid": (250.4, 420000.0, 930.4, 900000.0, 10000.0 / 566.95),
        "classes": [
            ("1", (1.0, 0.0, 0.0)), ("2", (1.0, 1.0, 0.0)), ("3", (0.0, 0.302, 0.659)),
            ("4ก", (0.902, 0.596, 0.0)), ("4ข", (1.0, 0.745, 0.91)), ("4ค", (1.0, 0.0, 0.773)),
            ("5", (0.451, 0.149, 0.0)), ("6 (1)", (0.333, 1.0, 0.0)), ("6 (1)", (0.298, 0.902, 0.0)),
            ("6 (2)", (0.149, 0.451, 0.0)), ("7", (1.0, 0.827, 0.498)), ("7", (0.961, 0.792, 0.478)),
            ("8", (0.451, 0.698, 1.0)), ("น้ำ", (0.745, 0.91, 1.0)),
        ],
        "hatch": [],
    },
    "plan": {
        "doc": "ผังเมืองรวมจังหวัดภูเก็ต (ฉบับที่ 4) พ.ศ. 2558",
        "title": "แผนผังกำหนดการใช้ประโยชน์ที่ดินท้ายกฎกระทรวงให้ใช้บังคับผังเมืองรวมจังหวัดภูเก็ต (ฉบับที่ 4) พ.ศ. 2558",
        "page": 11,
        "frame": (82.92, 248.64, 768.24, 1609.08),
        # ticks: x 102.0 / 215.4 / … = E 420000 / 422000 / …; y 1503.48 = N 856000, 113.4 pt = 2 km
        "grid": (102.0, 420000.0, 1503.48, 856000.0, 2000.0 / 113.4),
        # the plan's grid is the older datum: its coastline lies on the 2567 map's (WGS 84 — the old town of Thalang
        # Road at its WGS 84 position falls in the small area 4 (1)) best at ΔE −300 m, ΔN +280 m (0.2 % of the land
        # pixels on the sea, against 3.8 % unshifted) — measured, applied so both maps read the same E N
        "shift": (-300.0, 280.0),
        "classes": [
            ("สีเหลือง", (1.0, 0.905, 0.0)), ("สีส้ม", (0.961, 0.51, 0.123)), ("สีแดง", (0.93, 0.111, 0.141)),
            ("สีม่วงอ่อน", (0.631, 0.329, 0.63)), ("สีเขียว", (0.0, 0.65, 0.315)),
            ("สีเขียวอ่อน", (0.552, 0.778, 0.247)), ("สีเขียวมะกอก", (0.344, 0.455, 0.203)),
            ("สีฟ้า", (0.599, 0.849, 0.897)), ("สีเทาอ่อน", (0.696, 0.704, 0.713)),
            ("สีน้ำเงิน", (0.0, 0.401, 0.702)), ("สีชมพู", (0.95, 0.494, 0.621)),
            ("แถบสีน้ำตาลอ่อน", (0.895, 0.669, 0.422)), ("ขาว", (1.0, 1.0, 1.0)),
        ],
        # (base, stripe, the hatched class): stripes of white or light brown over the base colour
        "hatch": [("สีเขียวอ่อน", "ขาว", "สีเขียวอ่อนมีเส้นทแยงสีขาว"),
                  ("สีฟ้า", "ขาว", "สีฟ้ามีเส้นทแยงสีขาว"),
                  ("สีฟ้า", "แถบสีน้ำตาลอ่อน", "สีฟ้ามีเส้นทแยงสีน้ำตาลอ่อน")],
    },
}


def _insets(page, frame):
    """Rectangles drawn inside the frame that hold maps at another scale (the key map, the islands' boxes)."""
    x0, y0, x1, y1 = frame
    out = []
    for d in page.get_drawings():
        r = d["rect"]
        if (len(d["items"]) <= 5 and all(i[0] in ("l", "re", "qu") for i in d["items"]) and 150 < r.width < 0.4 * (x1 - x0) and 150 < r.height < 0.4 * (y1 - y0)
                and r.x0 > x0 and r.x1 < x1 + 1 and r.y0 > y0 and r.y1 < y1):
            out.append((r.x0, r.y0, r.x1, r.y1))
    return out


def _box_mean(a: np.ndarray, r: int) -> np.ndarray:
    """Mean of ``a`` over a (2r+1)² window (summed-area table — no SciPy in the program)."""
    p = np.pad(a.astype(np.float32), r + 1, mode="edge")
    c = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    s = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return s[: a.shape[0], : a.shape[1]] / float(k * k)


def _fill_gaps(cls, steps):
    out = cls.copy()
    for _ in range(steps):
        z = out == 0
        if not z.any():
            break
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.roll(np.roll(out, dy, 0), dx, 1)
            take = z & (sh != 0)
            out[take] = sh[take]
            z &= ~take
    return out


def _majority(cls, n, passes):
    out = cls.copy()
    for _ in range(passes):
        best = np.zeros(out.shape, np.float32)
        arg = out.copy()
        for c in range(1, n + 1):
            m = _box_mean(out == c, 1)
            win = m > best
            arg[win] = c
            best[win] = m[win]
        keep = out == 0
        arg[keep] = 0
        out = arg
    return out


def build_map(pdf, spec) -> dict:
    import pymupdf
    pymupdf.TOOLS.set_aa_level(0)
    page = pymupdf.open(pdf)[spec["page"]]
    x0, y0, x1, y1 = spec["frame"]
    xr, er, yr, nr, mpp = spec["grid"]
    dpi = 72.0 * mpp / PX
    z = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=pymupdf.Rect(x0, y0, x1, y1), alpha=False)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.float32) / 255
    names = []
    for nm, _c in spec["classes"]:
        if nm not in names:
            names.append(nm)
    cols = np.array([c for _n, c in spec["classes"]], np.float32)
    idx = np.array([names.index(n) + 1 for n, _c in spec["classes"]], np.uint8)
    dist = ((img[:, :, None, :] - cols[None, None, :, :]) ** 2).sum(-1)
    best = dist.argmin(-1)
    cls = np.where(dist.min(-1) < 0.012, idx[best], 0).astype(np.uint8)
    sc = pix.width / (x1 - x0)
    for ix0, iy0, ix1, iy1 in _insets(page, spec["frame"]):
        cls[int((iy0 - y0) * sc):int((iy1 - y0) * sc) + 2, int((ix0 - x0) * sc):int((ix1 - x0) * sc) + 2] = 0
    if spec["hatch"]:
        r = max(2, int(round(9.0 * mpp / PX)))          # about one stripe period (≈ 16 pt) across
        out = cls.copy()
        for base, stripe, new in spec["hatch"]:
            b, s = names.index(base) + 1, names.index(stripe) + 1
            fb, fs = _box_mean(cls == b, r), _box_mean(cls == s, r)
            hit = (fs > 0.18) & (fb > 0.18) & (fb + fs > 0.75) & np.isin(cls, (b, s))
            names.append(new)
            out[hit] = len(names)
        cls = out
        cls[np.isin(cls, [names.index("ขาว") + 1])] = 0
    # the map's own lines and labels (contours, roads, names) are not a class: their pixels take their
    # neighbours' class, a few pixels deep; then a 3 × 3 majority settles the stripes' edges (owner 30 Dec: the zones
    # coloured on the parcel's map)
    cls = _fill_gaps(cls, 4)
    cls = _majority(cls, len(names), 2)
    de, dn = spec.get("shift") or (0.0, 0.0)
    e0 = er + (x0 - xr) * mpp + de
    n0 = nr - (y0 - yr) * mpp + dn
    px = (x1 - x0) * mpp / cls.shape[1]
    colours = {}
    for nm, c in spec["classes"]:
        colours.setdefault(nm, [round(v, 3) for v in c])
    for base, stripe, new in spec["hatch"]:                         # a hatched class: its base and its stripe
        colours[new] = colours[base] + colours[stripe]
    return {"cls": cls, "meta": {"doc": spec["doc"], "title": spec["title"], "e0": e0, "n0": n0, "px": px,
                                 "classes": names, "colours": colours, "datum": "UTM โซน 47 N (WGS 84)",
                                 "shift": [de, dn]}}


def main(argv):
    prov, env_pdf, plan_pdf = argv[1], argv[2], argv[3]
    spec = {"ภูเก็ต": PHUKET}[prov]
    out = {}
    meta = {}
    for key, pdf in (("env", env_pdf), ("plan", plan_pdf)):
        m = build_map(pdf, spec[key])
        out[key] = m["cls"]
        meta[key] = m["meta"]
        print(key, m["cls"].shape, {n: int((m["cls"] == i + 1).sum()) for i, n in enumerate(m["meta"]["classes"])})
    dst = Path(__file__).resolve().parents[1] / "3d" / "resources" / "standards" / f"zoning_map_{prov}.npz"
    np.savez_compressed(dst, meta=np.array(json.dumps(meta, ensure_ascii=False)), **out)
    print(dst, dst.stat().st_size)


if __name__ == "__main__":
    main(sys.argv)
