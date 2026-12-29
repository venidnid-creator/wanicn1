# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — แคตตาล็อกประตู หน้าต่าง สุขภัณฑ์ และวัสดุผิวห้อง
"""What a plan of WANIC ออกแบบอาคาร can be fitted with, and how each item
is billed by the 2569 criteria:

* doors and windows by type (``D1`` … ``W5``) — a set is billed as its
  parts, as หลักเกณฑ์ 4.2 ข้อ 5.2 lists them: frame (ชุด), leaves (บาน),
  hardware (ชุด) and glass (ตร.ฟ.), each with its ว480 2.5 labour;
* sanitary ware and bathroom fittings, counted in ชุด with ว480 2.6;
* room finishes (floor, wall tiles, ceiling) by room type, from the unit
  material recipes of the criteria.

Sizes are the usual Thai residential ones and can be changed per item.
"""
from __future__ import annotations

import re

SQFT_PER_M2 = 10.7639

# ---------------------------------------------------------------------------
# Doors and windows
# ---------------------------------------------------------------------------

#: code → spec. ``frame``: wood | alu; ``leaf``: wood | prefab | alu |
#: none; ``leaves``: number of leaves; ``glass``: share of the opening
#: glazed (0–1); ``slide``: a sliding set.
#: The sizes doors and windows are made and sold in (กว้าง × สูง, metres),
#: with what each is usually for — the «ขนาดมาตรฐาน» choice of the panel.
STANDARD_SIZES = {
    "door": [(0.70, 2.00, "ประตูห้องน้ำ"), (0.80, 2.00, "ประตูห้องน้ำ/ห้องเก็บของ"),
             (0.90, 2.00, "ประตูห้องนอน/ห้องทั่วไป"), (1.00, 2.00, "ประตูทางเข้าบานเดี่ยว"),
             (1.20, 2.00, "ประตูบานคู่เล็ก"), (1.50, 2.00, "ประตูบานคู่"),
             (1.60, 2.00, "ประตูบานคู่ทางเข้า"), (1.80, 2.00, "ประตูบานคู่/บานเลื่อน 2 บาน"),
             (2.00, 2.05, "ประตูบานเลื่อนอลูมิเนียม 2 บาน"),
             (2.40, 2.05, "ประตูบานเลื่อนอลูมิเนียม 4 บาน"),
             (3.00, 2.05, "ประตูบานเลื่อนอลูมิเนียม 4 บาน (กว้าง)")],
    "window": [(0.40, 0.50, "ช่องแสง/บานเกล็ดห้องน้ำ"), (0.50, 1.00, "หน้าต่างบานเดี่ยวแคบ"),
               (0.60, 1.10, "หน้าต่างบานเดี่ยว"), (0.80, 1.10, "หน้าต่างบานเดี่ยว"),
               (1.00, 1.10, "หน้าต่างบานคู่เล็ก"), (1.20, 1.10, "หน้าต่างบานคู่"),
               (1.20, 1.20, "หน้าต่างบานคู่/บานเลื่อน"), (1.50, 1.20, "หน้าต่างบานเลื่อน 2 บาน"),
               (1.60, 1.20, "หน้าต่างบานเลื่อน 2 บาน"), (1.80, 1.20, "หน้าต่างบานเลื่อน 2 บาน"),
               (2.00, 1.20, "หน้าต่างบานเลื่อน 4 บาน"), (2.40, 1.20, "หน้าต่างบานเลื่อน 4 บาน"),
               (1.20, 1.50, "หน้าต่างสูง (ห้องนั่งเล่น)"), (1.80, 1.50, "หน้าต่างสูง (ห้องนั่งเล่น)")],
}


OPENING_TYPES = {
    "D1": dict(kind="door", name="ประตูบานเปิดเดี่ยว ไม้", w=0.90, h=2.00,
               frame="wood", leaf="wood", leaves=1, glass=0.0, slide=False),
    "D2": dict(kind="door", name="ประตูบานเปิดคู่ ไม้", w=1.60, h=2.00,
               frame="wood", leaf="wood", leaves=2, glass=0.0, slide=False),
    "D3": dict(kind="door", name="ประตูห้องน้ำ PVC/UPVC สำเร็จรูป", w=0.70,
               h=2.00, frame="wood", leaf="prefab", leaves=1, glass=0.0,
               slide=False),
    "D4": dict(kind="door", name="ประตูบานเลื่อนไม้", w=1.80, h=2.00,
               frame="wood", leaf="wood", leaves=2, glass=0.0, slide=True),
    "D5": dict(kind="door", name="ประตูกระจกกรอบอลูมิเนียม", w=0.90, h=2.00,
               frame="alu", leaf="alu", leaves=1, glass=0.8, slide=False),
    "D15": dict(kind="door", name="ประตูไม้สักบานเปิดเดี่ยว ลูกฟักแกะลาย", w=0.90,
                h=2.00, frame="teak", leaf="teak", leaves=1, glass=0.0, slide=False,
                panels=True),
    "D16": dict(kind="door", name="ประตูไม้สักบานเปิดคู่ ลูกฟักแกะลาย", w=1.60,
                h=2.00, frame="teak", leaf="teak", leaves=2, glass=0.0, slide=False,
                panels=True),
    "D17": dict(kind="door", name="ประตูกระจกเปลือยบานเปิดคู่ (เทมเปอร์ 10 มม.)",
                w=1.60, h=2.10, frame="alu", leaf="alu", leaves=2, glass=0.95,
                slide=False),
    "W1": dict(kind="window", name="หน้าต่างบานเปิดคู่ ไม้", w=1.20, h=1.10,
               sill=0.90, frame="wood", leaf="wood", leaves=2, glass=0.7,
               slide=False),
    "W2": dict(kind="window", name="หน้าต่างบานเลื่อนอลูมิเนียม", w=1.20,
               h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=2,
               glass=0.85, slide=True),
    "W3": dict(kind="window", name="หน้าต่างบานกระทุ้ง อลูมิเนียม", w=0.60,
               h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=1,
               glass=0.85, slide=False),
    "W4": dict(kind="window", name="ช่องแสงกระจกติดตาย", w=0.60, h=0.60,
               sill=1.80, frame="wood", leaf="none", leaves=0, glass=0.85,
               slide=False),
    "W5": dict(kind="window", name="หน้าต่างบานเกล็ดกระจก", w=0.60, h=1.10,
               sill=0.90, frame="alu", leaf="alu", leaves=1, glass=0.9,
               slide=False),
    # -- ประตู-หน้าต่างอลูมิเนียมสำเร็จรูป (ขนาดมาตรฐานตามแคตตาล็อกผู้ผลิต) --
    # ``transom``: fixed glass over the leaves (m); ``side``: a fixed glass
    # side light (m); ``fixed``: leaves of a slider that do not move
    "D6": dict(kind="door", name="ประตูอลูมิเนียมบานเปิดเดี่ยว", w=0.90, h=2.05,
               frame="alu", leaf="alu", leaves=1, glass=0.8, slide=False),
    "D7": dict(kind="door", name="ประตูอลูมิเนียมบานเปิดคู่", w=1.60, h=2.05,
               frame="alu", leaf="alu", leaves=2, glass=0.8, slide=False),
    "D8": dict(kind="door", name="ประตูอลูมิเนียมบานเลื่อน 2 บาน", w=1.80, h=2.05,
               frame="alu", leaf="alu", leaves=2, glass=0.85, slide=True),
    "D9": dict(kind="door", name="ประตูอลูมิเนียมบานเลื่อน 4 บาน", w=2.80, h=2.05,
               frame="alu", leaf="alu", leaves=4, glass=0.85, slide=True),
    "D10": dict(kind="door", name="ประตูอลูมิเนียมบานเลื่อน + ติดตาย", w=1.80,
                h=2.05, frame="alu", leaf="alu", leaves=2, glass=0.85, slide=True,
                fixed=1),
    "D11": dict(kind="door", name="ประตูอลูมิเนียมบานเปิด + ช่องแสงบน", w=0.90,
                h=2.45, frame="alu", leaf="alu", leaves=1, glass=0.85,
                slide=False, transom=0.40),
    "D12": dict(kind="door", name="ประตูอลูมิเนียมบานเปิดคู่ + ช่องแสงบน", w=1.60,
                h=2.45, frame="alu", leaf="alu", leaves=2, glass=0.85,
                slide=False, transom=0.40),
    "D13": dict(kind="door", name="ประตูอลูมิเนียมบานเปิด + ติดตายข้าง", w=1.30,
                h=2.05, frame="alu", leaf="alu", leaves=1, glass=0.85,
                slide=False, side=0.40),
    "D14": dict(kind="door", name="ประตูอลูมิเนียมบานเลื่อน 2 บาน + ช่องแสงบน",
                w=1.80, h=2.45, frame="alu", leaf="alu", leaves=2, glass=0.85,
                slide=True, transom=0.40),
    "W6": dict(kind="window", name="หน้าต่างอลูมิเนียมบานเลื่อน 4 บาน", w=2.40,
               h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=4, glass=0.85,
               slide=True),
    "W7": dict(kind="window", name="หน้าต่างอลูมิเนียมบานเลื่อน + ติดตาย", w=1.80,
               h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=2, glass=0.85,
               slide=True, fixed=1),
    "W8": dict(kind="window", name="หน้าต่างอลูมิเนียมบานกระทุ้งคู่", w=1.20,
               h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=2, glass=0.85,
               slide=False),
    "W9": dict(kind="window", name="หน้าต่างอลูมิเนียมบานเปิดคู่ + ช่องแสงบน",
               w=1.20, h=1.50, sill=0.60, frame="alu", leaf="alu", leaves=2,
               glass=0.85, slide=False, transom=0.40),
    "W10": dict(kind="window", name="หน้าต่างอลูมิเนียมบานติดตาย (Fix)", w=1.80,
                h=1.50, sill=0.60, frame="alu", leaf="none", leaves=0, glass=0.9,
                slide=False),
    "W11": dict(kind="window", name="หน้าต่างอลูมิเนียมบานเปิดเดี่ยว", w=0.60,
                h=1.10, sill=0.90, frame="alu", leaf="alu", leaves=1, glass=0.85,
                slide=False),
}
DEFAULT_STYLE = {"door": "D1", "window": "W1"}

# -- หน้าต่างสำเร็จรูป 30 แบบ (owner, 6 Dec: the chart «หน้าต่างสำเร็จรูป 30 แบบ» — Minimal 5, Classic 5,
# Loft 5, Café 3, Everyday 5, Japanese 4, Tropical 3) and the arched and round windows. Extra keys:
# ``family`` (the chart's group), ``colour`` (the frame's paint: black / white / grey / alu /
# wood / wood_dark), ``grid`` (muntins: columns × rows of panes in every glass leaf), ``frost``
# (fluted / frosted glass), ``shape`` ("arch": a semicircular head, "round": an oculus).
FAMILIES = ("มินิมอล", "คลาสสิก", "ลอฟต์", "คาเฟ่", "บ้านทั่วไป", "ญี่ปุ่น", "ทรอปิคอล", "โค้ง-กลม")


def _w(family, name, w, h, sill, leaves, colour, frame="alu", slide=False, grid=None, **kw):
    return dict(kind="window", name=f"{family}: {name}", w=w, h=h, sill=sill, frame=frame,
                leaf=("none" if leaves == 0 else "wood" if frame == "wood" else "alu"), leaves=leaves,
                glass=kw.pop("glass", 0.85), slide=slide, family=family, colour=colour, grid=grid, **kw)


_SERIES = [
    # มินิมอล: slim black aluminium, big clear panes
    _w("มินิมอล", "บานติดตายสูง กรอบดำ", 0.80, 1.60, 0.50, 0, "black", glass=0.92),
    _w("มินิมอล", "บานเปิดคู่ กรอบดำ", 1.20, 1.10, 0.90, 2, "black"),
    _w("มินิมอล", "บานเลื่อน 2 บานกว้าง กรอบดำ", 1.80, 1.10, 0.90, 2, "black", slide=True),
    _w("มินิมอล", "บานกระทุ้งแถบยาว 3 ช่อง กรอบดำ", 1.80, 0.50, 1.60, 3, "black"),
    _w("มินิมอล", "บานติดตายสี่เหลี่ยม กรอบดำ", 1.00, 1.20, 0.80, 0, "black", glass=0.92),
    # คลาสสิก: white frames, a muntin grid
    _w("คลาสสิก", "บานเปิดคู่ลูกฟักกระจก 2x3 กรอบขาว", 1.20, 1.10, 0.90, 2, "white", grid=(2, 3)),
    _w("คลาสสิก", "บานเปิดเดี่ยวทรงสูง ลูกฟัก 2x4", 0.60, 1.40, 0.70, 1, "white", grid=(2, 4)),
    _w("คลาสสิก", "บานเปิดเดี่ยว ลูกฟัก 1x3", 0.60, 1.20, 0.80, 1, "white", grid=(1, 3)),
    _w("คลาสสิก", "บานเปิด 4 บาน ลูกฟัก 2x3 กรอบขาว", 2.40, 1.20, 0.80, 4, "white", grid=(2, 3)),
    _w("คลาสสิก", "บานฝรั่งเศสคู่ทรงสูง ลูกฟัก 2x4", 1.20, 1.80, 0.30, 2, "white", grid=(2, 4)),
    # ลอฟต์: black steel-look frames, a heavy grid, fluted glass
    _w("ลอฟต์", "บานติดตายตาราง 3x3 กรอบดำ", 1.20, 1.50, 0.60, 0, "black", grid=(3, 3), glass=0.90),
    _w("ลอฟต์", "บานกระทุ้งคู่แถบเตี้ย กรอบดำ", 1.00, 0.50, 1.60, 2, "black"),
    _w("ลอฟต์", "บานเปิดคู่ ลูกฟัก 1x2 + ช่องแสงบน", 1.20, 1.60, 0.50, 2, "black", grid=(1, 2), transom=0.40),
    _w("ลอฟต์", "บานเปิด 3 บาน ลูกฟัก 1x3", 1.50, 1.50, 0.60, 3, "black", grid=(1, 3)),
    _w("ลอฟต์", "บานเลื่อนกระจกลอนลูกฟูก กรอบดำ", 1.80, 1.00, 1.00, 2, "black", slide=True, frost=True),
    # คาเฟ่: wide shopfront glass
    _w("คาเฟ่", "บานใหญ่ 3 ช่อง (เลื่อน+ติดตาย) สูงจรดพื้น", 3.00, 2.10, 0.10, 3, "black", slide=True,
       fixed=1, glass=0.92),
    _w("คาเฟ่", "บานกระทุ้งคู่แนวยาว กรอบดำ", 1.80, 0.60, 1.10, 2, "black"),
    _w("คาเฟ่", "บานติดตายตาราง 4x2 กรอบดำ", 1.80, 1.20, 0.80, 0, "black", grid=(4, 2), glass=0.90),
    # บ้านทั่วไป: the everyday aluminium sets
    _w("บ้านทั่วไป", "บานเลื่อน 2 บาน อลูมิเนียมสีธรรมชาติ", 1.20, 1.10, 0.90, 2, "alu", slide=True),
    _w("บ้านทั่วไป", "บานเลื่อนแถบสูง (ห้องน้ำ/ครัว)", 1.20, 0.50, 1.60, 2, "alu", slide=True),
    _w("บ้านทั่วไป", "ช่องระบายอากาศเล็ก 40x40", 0.40, 0.40, 1.80, 1, "alu"),
    _w("บ้านทั่วไป", "บานเลื่อน 3 ช่อง อลูมิเนียมสีเทา", 1.80, 1.20, 0.80, 3, "grey", slide=True, fixed=1),
    _w("บ้านทั่วไป", "บานกระทุ้งแถบยาว 3 ช่อง", 2.40, 0.50, 1.60, 3, "alu"),
    # ญี่ปุ่น: dark wood, a fine grid (shoji)
    _w("ญี่ปุ่น", "บานเลื่อนไม้ ตาราง 3x3 (โชจิ)", 1.50, 1.00, 0.90, 2, "wood_dark", frame="wood",
       slide=True, grid=(3, 3), frost=True),
    _w("ญี่ปุ่น", "บานติดตายไม้สี่เหลี่ยม ตาราง 3x3", 0.90, 0.90, 1.00, 0, "wood_dark", frame="wood",
       grid=(3, 3), frost=True),
    _w("ญี่ปุ่น", "บานเปิดไม้ 3 บาน ซี่ตั้ง", 1.20, 1.20, 0.80, 3, "wood_dark", frame="wood", grid=(2, 1)),
    _w("ญี่ปุ่น", "บานเลื่อนไม้แถบเตี้ย ตาราง 3x2", 1.80, 0.60, 1.10, 2, "wood_dark", frame="wood",
       slide=True, grid=(3, 2), frost=True),
    # ทรอปิคอล: warm wood, tall leaves for the breeze
    _w("ทรอปิคอล", "บานเปิดไม้ 3 บานทรงสูง", 1.50, 1.80, 0.40, 3, "wood", frame="wood", glass=0.7),
    _w("ทรอปิคอล", "บานเปิดไม้ 3 บาน", 1.50, 1.00, 0.90, 3, "wood", frame="wood", glass=0.7),
    _w("ทรอปิคอล", "บานเปิดคู่ไม้ ลูกฟัก 2x4 ทรงสูง", 1.20, 1.80, 0.40, 2, "wood", frame="wood",
       grid=(2, 4), glass=0.7),
    # โค้ง-กลม: the arched and the round window (owner: «เพิ่มหน้าต่างโค้ง หน้าต่างกลม»)
    _w("โค้ง-กลม", "หน้าต่างโค้งบน (Arch) บานเปิดคู่ + ช่องแสงครึ่งวงกลม", 1.20, 1.80, 0.60, 2, "white",
       shape="arch", glass=0.80),
    _w("โค้ง-กลม", "หน้าต่างกลม (Oculus) ติดตาย", 0.80, 0.80, 1.40, 0, "white", shape="round",
       glass=0.80 * 3.14159 / 4),
]
for _i, _sp in enumerate(_SERIES, start=12):
    OPENING_TYPES[f"W{_i}"] = _sp


# -- ประตู 200 แบบ และหน้าต่าง 200 แบบ ตามทรงที่นิยมในปัจจุบัน (owner, 10 Dec «เพิ่มเติมประตู ทรงมินิมอล ทรงนอดิก
# ทรงสแปน ทรงสวยๆ ยอดนิยมในปัจจุบันมา สัก 200 ตัวอย่างให้เลือก หน้าต่างด้วย»). Each family: its colours and
# materials, the layouts its houses use, two or three common sizes — every set built from the same keys the
# 3D, the plan symbols, the door-window schedule and the BOQ already read (frame / leaf / leaves / glass /
# slide / fixed / transom / side / grid / frost / panels / colour). Codes D101… and W101…
STYLE_FAMILIES = ("มินิมอล", "นอร์ดิก", "สเปน", "โมเดิร์น", "ลอฟต์", "คลาสสิก", "ญี่ปุ่น-มูจิ", "ทรอปิคอล-บาหลี",
                  "ไทยประยุกต์", "ห้องน้ำ-บริการ")
_COL_TH = {"black": "กรอบดำ", "white": "สีขาว", "grey": "สีเทา", "alu": "อลูมิเนียม", "wood": "ไม้สีธรรมชาติ",
           "wood_dark": "ไม้สีเข้ม", "teak": "ไม้สัก"}


def _mat(colour):
    """frame / leaf material of a colour: the wood tones are timber sets, the paints aluminium (a black or
    white aluminium frame is how the minimal and the Nordic houses are built)."""
    if colour in ("wood", "wood_dark"):
        return "wood", "wood"
    if colour == "teak":
        return "teak", "teak"
    return "alu", "alu"


def _d(family, name, w, h, leaves, colour, glass=0.0, **kw):
    fr, lf = _mat(colour)
    lf = kw.pop("leaf", lf)
    fr = kw.pop("frame", fr)
    return dict(kind="door", name=f"{family}: {name} ({_COL_TH.get(colour, colour)})", w=w, h=h, frame=fr,
                leaf=lf, leaves=leaves, glass=glass, slide=kw.pop("slide", False), family=family,
                colour=colour, grid=kw.pop("grid", None), **kw)


def _wn(family, name, w, h, sill, leaves, colour, glass=0.85, **kw):
    fr, lf = _mat(colour)
    return dict(kind="window", name=f"{family}: {name} ({_COL_TH.get(colour, colour)})", w=w, h=h, sill=sill,
                frame=fr, leaf="none" if leaves == 0 else lf, leaves=leaves, glass=glass,
                slide=kw.pop("slide", False), family=family, colour=colour, grid=kw.pop("grid", None), **kw)


def _door_styles() -> list:
    out = []
    A = out.append
    # มินิมอล: flush leaves, black frames, full-height glass, hidden-frame sliders
    for c in ("black", "white", "wood"):
        A(_d("มินิมอล", "บานเปิดเรียบ ไร้ลวดลาย", 0.90, 2.10, 1, c))
        A(_d("มินิมอล", "บานเปิดเรียบสูงจรดฝ้า", 0.90, 2.40, 1, c))
    for c in ("black", "grey"):
        A(_d("มินิมอล", "บานเปิดกระจกเต็มบาน", 0.90, 2.10, 1, c, glass=0.92))
        A(_d("มินิมอล", "บานเลื่อนกระจก 2 บาน กรอบบาง", 1.80, 2.10, 2, c, glass=0.92, slide=True))
        A(_d("มินิมอล", "บานเลื่อนกระจก 4 บาน กรอบบาง", 3.00, 2.40, 4, c, glass=0.92, slide=True))
        A(_d("มินิมอล", "บานเลื่อน + ติดตาย สูงจรดฝ้า", 2.40, 2.40, 2, c, glass=0.92, slide=True, fixed=1))
        A(_d("มินิมอล", "บานเปิด + ติดตายข้าง", 1.30, 2.10, 1, c, glass=0.92, side=0.40))
    A(_d("มินิมอล", "บานเปิดคู่เรียบ", 1.60, 2.10, 2, "white"))
    A(_d("มินิมอล", "บานแกนหมุน (Pivot) ไม้กว้าง", 1.20, 2.40, 1, "wood"))
    A(_d("มินิมอล", "บานแกนหมุน (Pivot) ดำ", 1.20, 2.40, 1, "black"))
    A(_d("มินิมอล", "บานเลื่อนแขวน (Barn) ไม้", 1.00, 2.20, 1, "wood", slide=True))
    A(_d("มินิมอล", "บานเปิดช่องกระจกแนวตั้ง", 0.90, 2.10, 1, "wood", glass=0.25))
    A(_d("มินิมอล", "บานเปิดคู่กระจกเต็มบาน", 1.60, 2.10, 2, "black", glass=0.92))
    # นอร์ดิก: white and pale wood, a light glass strip, a little muntin grid, a transom
    for c in ("white", "wood"):
        A(_d("นอร์ดิก", "บานเปิดไม้เรียบ", 0.90, 2.00, 1, c))
        A(_d("นอร์ดิก", "บานเปิดกระจกลูกฟัก 1x3", 0.90, 2.00, 1, c, glass=0.6, grid=(1, 3)))
        A(_d("นอร์ดิก", "บานเปิดกระจกลูกฟัก 2x4", 0.90, 2.10, 1, c, glass=0.7, grid=(2, 4)))
        A(_d("นอร์ดิก", "บานเปิดคู่ลูกฟัก 2x4", 1.60, 2.10, 2, c, glass=0.7, grid=(2, 4)))
        A(_d("นอร์ดิก", "บานเปิด + ช่องแสงบน", 0.90, 2.40, 1, c, glass=0.6, transom=0.35))
        A(_d("นอร์ดิก", "บานเลื่อนลูกฟัก 1x3", 1.80, 2.10, 2, c, glass=0.7, slide=True, grid=(1, 3)))
        A(_d("นอร์ดิก", "บานเปิดคู่ + ช่องแสงบน ลูกฟัก", 1.60, 2.45, 2, c, glass=0.7, grid=(1, 3), transom=0.40))
        A(_d("นอร์ดิก", "บานกระจกฝ้าแถบเดียว", 0.90, 2.00, 1, c, glass=0.25, frost=True))
    A(_d("นอร์ดิก", "บานเปิดสีเทาอ่อนลูกฟัก 1x2", 0.90, 2.00, 1, "grey", glass=0.6, grid=(1, 2)))
    A(_d("นอร์ดิก", "บานฝรั่งเศสคู่ไม้ขาว ลูกฟัก 3x5", 1.60, 2.20, 2, "white", glass=0.8, grid=(3, 5)))
    A(_d("นอร์ดิก", "บานเลื่อนแขวน (Barn) ขาว", 1.00, 2.20, 1, "white", slide=True))
    A(_d("นอร์ดิก", "บานเปิด + ติดตายข้าง ลูกฟัก", 1.30, 2.10, 1, "white", glass=0.7, grid=(1, 3), side=0.40))
    # สเปน: dark carved wood, double doors with a fanlight, wrought-iron-like black grids
    for c in ("wood_dark", "teak"):
        A(_d("สเปน", "บานเปิดคู่ไม้ลูกฟัก", 1.60, 2.20, 2, c, panels=True))
        A(_d("สเปน", "บานเปิดคู่ไม้ลูกฟัก + ช่องแสงบน", 1.60, 2.60, 2, c, panels=True, transom=0.40))
        A(_d("สเปน", "บานเปิดเดี่ยวไม้ลูกฟัก", 0.90, 2.20, 1, c, panels=True))
        A(_d("สเปน", "บานเปิดเดี่ยว + ช่องแสงบน", 1.00, 2.60, 1, c, panels=True, transom=0.40))
        A(_d("สเปน", "บานเปิดคู่กระจกลูกฟัก 2x5", 1.60, 2.40, 2, c, glass=0.7, grid=(2, 5)))
        A(_d("สเปน", "บานเปิดคู่ทางเข้าใหญ่", 1.80, 2.60, 2, c, panels=True))
        A(_d("สเปน", "บานเปิดคู่ + ติดตายข้าง", 2.10, 2.40, 2, c, panels=True, side=0.40))
    for c in ("black", "white"):
        A(_d("สเปน", "บานฝรั่งเศสคู่ลูกฟัก 2x5 สู่ระเบียง", 1.60, 2.40, 2, c, glass=0.85, grid=(2, 5)))
        A(_d("สเปน", "บานฝรั่งเศสคู่ + ช่องแสงบน", 1.60, 2.70, 2, c, glass=0.85, grid=(2, 4), transom=0.45))
        A(_d("สเปน", "บานเปิดเดี่ยวกระจกลูกฟัก 1x5", 0.90, 2.30, 1, c, glass=0.8, grid=(1, 5)))
    # โมเดิร์น: wide glass, grey aluminium, big pivots, full-height sliders
    for c in ("grey", "black", "alu"):
        A(_d("โมเดิร์น", "บานเลื่อนกระจก 2 บาน", 2.00, 2.20, 2, c, glass=0.9, slide=True))
        A(_d("โมเดิร์น", "บานเลื่อนกระจก 4 บาน", 3.20, 2.40, 4, c, glass=0.9, slide=True))
        A(_d("โมเดิร์น", "บานเลื่อน 3 ช่อง (2 เลื่อน + ติดตาย)", 2.70, 2.40, 3, c, glass=0.9, slide=True, fixed=1))
        A(_d("โมเดิร์น", "บานเปิดคู่กระจก + ช่องแสงบน", 1.60, 2.60, 2, c, glass=0.9, transom=0.40))
        A(_d("โมเดิร์น", "บานเปิดกระจก + ติดตายข้าง", 1.40, 2.20, 1, c, glass=0.9, side=0.50))
    A(_d("โมเดิร์น", "บานแกนหมุนไม้ระแนง", 1.20, 2.60, 1, "wood_dark"))
    A(_d("โมเดิร์น", "บานเปิดไม้เรียบสีเข้ม", 1.00, 2.20, 1, "wood_dark"))
    A(_d("โมเดิร์น", "บานเปิดไม้ช่องกระจกแนวตั้ง", 1.00, 2.20, 1, "wood_dark", glass=0.25))
    A(_d("โมเดิร์น", "บานเปิดคู่ไม้ช่องกระจก", 1.80, 2.40, 2, "wood_dark", glass=0.3))
    A(_d("โมเดิร์น", "บานเลื่อนกระจกเทมเปอร์เปลือย", 1.80, 2.20, 2, "alu", glass=0.95, slide=True))
    # ลอฟต์: black steel-look grids, fluted glass, barn doors
    for g_ in ((2, 4), (3, 5), (1, 4)):
        A(_d("ลอฟต์", f"บานเปิดเหล็กดำตาราง {g_[0]}x{g_[1]}", 0.90, 2.10, 1, "black", glass=0.9, grid=g_))
        A(_d("ลอฟต์", f"บานเปิดคู่เหล็กดำตาราง {g_[0]}x{g_[1]}", 1.60, 2.10, 2, "black", glass=0.9, grid=g_))
        A(_d("ลอฟต์", f"บานเลื่อนเหล็กดำตาราง {g_[0]}x{g_[1]}", 1.80, 2.20, 2, "black", glass=0.9, slide=True,
             grid=g_))
    A(_d("ลอฟต์", "บานเปิด + ช่องแสงบน ตาราง 2x4", 0.90, 2.50, 1, "black", glass=0.9, grid=(2, 4), transom=0.40))
    A(_d("ลอฟต์", "บานเปิดกระจกลอนลูกฟูก", 0.90, 2.10, 1, "black", glass=0.9, frost=True))
    A(_d("ลอฟต์", "บานเลื่อนแขวน (Barn) ไม้เก่า", 1.00, 2.20, 1, "wood_dark", slide=True))
    A(_d("ลอฟต์", "บานเลื่อนแขวน (Barn) คู่", 1.80, 2.20, 2, "wood_dark", slide=True))
    A(_d("ลอฟต์", "บานเปิด + ติดตายข้าง ตาราง", 1.40, 2.20, 1, "black", glass=0.9, grid=(2, 4), side=0.50))
    A(_d("ลอฟต์", "บานพับเฟี้ยม 4 บาน ตาราง", 2.80, 2.20, 4, "black", glass=0.9, grid=(1, 3)))
    A(_d("ลอฟต์", "บานเปิดเทาเข้มกระจกฝ้า", 0.90, 2.10, 1, "grey", glass=0.8, frost=True))
    A(_d("ลอฟต์", "บานเลื่อน 4 บาน ตาราง 2x3", 3.00, 2.40, 4, "black", glass=0.9, slide=True, grid=(2, 3)))
    A(_d("ลอฟต์", "บานเปิดเทาเข้มตาราง 2x4", 0.90, 2.10, 1, "grey", glass=0.9, grid=(2, 4)))
    A(_d("ลอฟต์", "บานเปิดคู่ไม้เก่ากรุกระจกตาราง", 1.60, 2.20, 2, "wood_dark", glass=0.7, grid=(2, 4)))
    # คลาสสิก: white raised panels, French doors with grids, fanlights
    for c in ("white", "teak"):
        A(_d("คลาสสิก", "บานเปิดลูกฟัก 6 ช่อง", 0.90, 2.10, 1, c, panels=True))
        A(_d("คลาสสิก", "บานเปิดคู่ลูกฟัก", 1.60, 2.10, 2, c, panels=True))
        A(_d("คลาสสิก", "บานเปิดคู่ลูกฟัก + ช่องแสงบน", 1.60, 2.50, 2, c, panels=True, transom=0.40))
        A(_d("คลาสสิก", "บานฝรั่งเศสคู่ ลูกฟัก 3x5", 1.60, 2.20, 2, c, glass=0.8, grid=(3, 5)))
        A(_d("คลาสสิก", "บานเปิดกระจกลูกฟัก 3x5", 0.90, 2.10, 1, c, glass=0.7, grid=(3, 5)))
        A(_d("คลาสสิก", "บานเปิด + ติดตายข้าง ลูกฟัก", 1.30, 2.10, 1, c, panels=True, side=0.40))
        A(_d("คลาสสิก", "บานฝรั่งเศส + ช่องแสงบน", 1.60, 2.60, 2, c, glass=0.8, grid=(2, 4), transom=0.45))
    A(_d("คลาสสิก", "บานเปิดคู่ทางเข้าหลัก", 1.80, 2.40, 2, "white", panels=True))
    A(_d("คลาสสิก", "บานเปิดลูกฟักสีเทาเขียว", 0.90, 2.10, 1, "grey", panels=True))
    A(_d("คลาสสิก", "บานเลื่อนลูกฟัก 3x5", 1.80, 2.20, 2, "white", glass=0.8, slide=True, grid=(3, 5)))
    A(_d("คลาสสิก", "บานเปิดคู่ลูกฟักสีเทาเขียว", 1.60, 2.10, 2, "grey", panels=True))
    A(_d("คลาสสิก", "บานฝรั่งเศสคู่ไม้สักเข้ม ลูกฟัก 2x5", 1.60, 2.30, 2, "wood_dark", glass=0.8, grid=(2, 5)))
    # ญี่ปุ่น-มูจิ: pale wood, shoji grids, sliding everything
    for c in ("wood", "wood_dark"):
        A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนโชจิ ตาราง 3x6", 1.80, 2.00, 2, c, glass=0.85, slide=True, grid=(3, 6),
             frost=True))
        A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนโชจิ 4 บาน", 3.00, 2.00, 4, c, glass=0.85, slide=True, grid=(2, 5),
             frost=True))
        A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนไม้เรียบ", 1.80, 2.00, 2, c, slide=True))
        A(_d("ญี่ปุ่น-มูจิ", "บานเปิดไม้ซี่ระแนงตั้ง", 0.90, 2.00, 1, c, glass=0.6, grid=(4, 1), frost=True))
        A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนเดี่ยวช่องกระจก", 0.90, 2.00, 1, c, glass=0.4, slide=True, frost=True))
        A(_d("ญี่ปุ่น-มูจิ", "บานเปิดไม้เรียบ", 0.80, 2.00, 1, c))
        A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อน + ช่องแสงบนโชจิ", 1.80, 2.40, 2, c, glass=0.85, slide=True, grid=(2, 4),
             frost=True, transom=0.40))
        A(_d("ญี่ปุ่น-มูจิ", "บานเปิดกระจกลูกฟัก 1x4", 0.80, 2.00, 1, c, glass=0.8, grid=(1, 4)))
    A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนกระจกขาวมูจิ", 1.80, 2.10, 2, "white", glass=0.9, slide=True))
    A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนเทาอ่อน 2 บาน", 1.80, 2.10, 2, "grey", glass=0.85, slide=True, grid=(1, 3)))
    A(_d("ญี่ปุ่น-มูจิ", "บานเลื่อนโชจิ 3 ช่อง", 2.70, 2.00, 3, "wood", glass=0.85, slide=True, grid=(3, 6),
         frost=True, fixed=1))
    A(_d("ญี่ปุ่น-มูจิ", "บานเปิดคู่ไม้เรียบ", 1.50, 2.00, 2, "wood"))
    # ทรอปิคอล-บาหลี: carved teak, folding wood, louvre-look grids
    for c in ("teak", "wood_dark", "wood"):
        A(_d("ทรอปิคอล-บาหลี", "บานเปิดคู่ไม้แกะลาย", 1.60, 2.20, 2, c, panels=True))
        A(_d("ทรอปิคอล-บาหลี", "บานเฟี้ยมไม้ 4 บาน", 2.80, 2.20, 4, c))
        A(_d("ทรอปิคอล-บาหลี", "บานเปิดคู่ไม้กรุกระจก", 1.60, 2.20, 2, c, glass=0.6, grid=(1, 3)))
        A(_d("ทรอปิคอล-บาหลี", "บานเฟี้ยมกระจก 6 บาน", 3.60, 2.40, 6, c, glass=0.7, grid=(1, 3)))
        A(_d("ทรอปิคอล-บาหลี", "บานเปิดเดี่ยวไม้ระแนงเกล็ด", 0.90, 2.20, 1, c, glass=0.5, grid=(1, 8)))
        A(_d("ทรอปิคอล-บาหลี", "บานเปิดคู่ + ช่องแสงบน ไม้", 1.60, 2.60, 2, c, panels=True, transom=0.40))
    A(_d("ทรอปิคอล-บาหลี", "บานเลื่อนไม้ระแนง 2 บาน", 1.80, 2.20, 2, "teak", glass=0.5, slide=True, grid=(1, 8)))
    A(_d("ทรอปิคอล-บาหลี", "บานเลื่อนกระจกกรอบไม้ 4 บาน", 3.20, 2.40, 4, "wood", glass=0.85, slide=True))
    # ไทยประยุกต์: teak panels, tall double leaves, fanlights
    for c in ("teak", "wood_dark"):
        A(_d("ไทยประยุกต์", "บานเปิดคู่ไม้สักลูกฟัก", 1.60, 2.20, 2, c, panels=True))
        A(_d("ไทยประยุกต์", "บานเปิดคู่สูง + ช่องแสงบนลายไทย", 1.60, 2.70, 2, c, panels=True, transom=0.45))
        A(_d("ไทยประยุกต์", "บานเปิดเดี่ยวไม้สักลูกฟัก", 0.90, 2.20, 1, c, panels=True))
        A(_d("ไทยประยุกต์", "บานเฟี้ยมไม้ 4 บาน", 2.80, 2.40, 4, c, panels=True))
        A(_d("ไทยประยุกต์", "บานเปิดคู่กรุกระจกลูกฟัก 2x4", 1.60, 2.40, 2, c, glass=0.6, grid=(2, 4)))
        A(_d("ไทยประยุกต์", "บานเปิดคู่ + ติดตายข้าง", 2.10, 2.40, 2, c, panels=True, side=0.40))
        A(_d("ไทยประยุกต์", "บานเปิดคู่ห้องพระ", 1.20, 2.20, 2, c, panels=True))
        A(_d("ไทยประยุกต์", "บานเลื่อนไม้ลูกฟัก", 1.80, 2.20, 2, c, panels=True, slide=True))
    A(_d("ไทยประยุกต์", "บานเปิดคู่ขาวช่องแสงบน", 1.60, 2.60, 2, "white", panels=True, transom=0.40))
    A(_d("ไทยประยุกต์", "บานเปิดเดี่ยวไม้ + ช่องแสงบน", 0.90, 2.60, 1, "teak", panels=True, transom=0.40))
    A(_d("ไทยประยุกต์", "บานฝรั่งเศสคู่ไม้สัก ลูกฟัก 2x5", 1.60, 2.40, 2, "teak", glass=0.8, grid=(2, 5)))
    A(_d("ไทยประยุกต์", "บานเปิดคู่ทางเข้าใหญ่ไม้สัก", 2.00, 2.70, 2, "teak", panels=True))
    # ห้องน้ำ-บริการ: PVC / UPVC, louvred, frosted, small sizes
    for c in ("white", "grey", "wood"):
        A(_d("ห้องน้ำ-บริการ", "บาน PVC เรียบ", 0.70, 2.00, 1, c, leaf="prefab"))
        A(_d("ห้องน้ำ-บริการ", "บาน UPVC กระจกฝ้า", 0.70, 2.00, 1, c, glass=0.4, frost=True))
        A(_d("ห้องน้ำ-บริการ", "บานเปิดเกล็ดระบายอากาศ", 0.70, 2.00, 1, c, glass=0.3, grid=(1, 6), frost=True))
        A(_d("ห้องน้ำ-บริการ", "บานเลื่อนกระจกฝ้า", 0.80, 2.00, 1, c, glass=0.85, slide=True, frost=True))
        A(_d("ห้องน้ำ-บริการ", "บานพับห้องเก็บของ", 0.80, 2.00, 1, c, leaf="prefab"))
    A(_d("ห้องน้ำ-บริการ", "บานเปิดคู่ครัวไทยกระจกฝ้า", 1.40, 2.00, 2, "alu", glass=0.8, frost=True))
    A(_d("ห้องน้ำ-บริการ", "บานเลื่อนซักล้างอลูมิเนียม", 1.60, 2.00, 2, "alu", glass=0.85, slide=True))
    A(_d("ห้องน้ำ-บริการ", "บานเปิดเหล็กดำห้องเครื่อง", 0.90, 2.00, 1, "black", leaf="alu"))
    A(_d("ห้องน้ำ-บริการ", "บานเปิดบานเกล็ดอลูมิเนียม", 0.80, 2.00, 1, "alu", glass=0.6, grid=(1, 8)))
    A(_d("ห้องน้ำ-บริการ", "บาน PVC ช่องกระจกฝ้า", 0.70, 2.00, 1, "white", leaf="prefab", glass=0.0))
    return out


def _window_styles() -> list:
    out = []
    A = out.append
    fams = {
        "มินิมอล": ("black", "grey", "white"),
        "นอร์ดิก": ("white", "wood", "grey"),
        "สเปน": ("black", "white", "wood_dark"),
        "โมเดิร์น": ("grey", "black", "alu"),
        "ลอฟต์": ("black", "grey"),
        "คลาสสิก": ("white", "teak"),
        "ญี่ปุ่น-มูจิ": ("wood", "wood_dark", "white"),
        "ทรอปิคอล-บาหลี": ("teak", "wood", "wood_dark"),
        "ไทยประยุกต์": ("teak", "wood_dark", "white"),
        "ห้องน้ำ-บริการ": ("alu", "white", "grey"),
    }
    # each family's own layouts: (name, w, h, sill, leaves, extras)
    lay = {
        "มินิมอล": [("บานติดตายสูงจรดฝ้า", 0.80, 2.00, 0.20, 0, dict(glass=0.92)),
                    ("บานเปิดคู่กรอบบาง", 1.20, 1.20, 0.90, 2, {}),
                    ("บานเลื่อน 2 บานกว้าง", 1.80, 1.20, 0.90, 2, dict(slide=True)),
                    ("บานกระทุ้งแถบยาว", 1.80, 0.50, 1.60, 3, {}),
                    ("บานติดตาย + กระทุ้งล่าง", 1.20, 1.50, 0.60, 1, dict(transom=0.90)),
                    ("บานติดตายมุมกว้าง", 1.80, 1.80, 0.40, 0, dict(glass=0.92))],
        "นอร์ดิก": [("บานเปิดคู่ลูกฟัก 1x3", 1.20, 1.20, 0.90, 2, dict(grid=(1, 3))),
                   ("บานเปิดเดี่ยวทรงสูง", 0.60, 1.50, 0.60, 1, {}),
                   ("บานกระทุ้ง + ช่องแสงบน", 1.20, 1.50, 0.60, 2, dict(transom=0.40)),
                   ("บานติดตายลูกฟัก 2x2", 0.90, 0.90, 1.00, 0, dict(grid=(2, 2), glass=0.9)),
                   ("บานเปิด 3 บานลูกฟัก", 1.80, 1.20, 0.90, 3, dict(grid=(1, 2))),
                   ("บานเปิดจั่วห้องใต้หลังคา", 0.90, 0.90, 1.20, 1, {})],
        "สเปน": [("บานเปิดคู่ลูกฟัก 2x4", 1.20, 1.50, 0.70, 2, dict(grid=(2, 4))),
                ("บานเปิดคู่ทรงสูง ลูกฟัก 2x5", 1.00, 1.80, 0.40, 2, dict(grid=(2, 5))),
                ("บานเปิด + ช่องแสงบน", 1.20, 1.80, 0.60, 2, dict(grid=(2, 3), transom=0.45)),
                ("บานเปิดเดี่ยวช่องแคบ", 0.50, 1.20, 0.90, 1, dict(grid=(1, 3))),
                ("บานติดตายสี่เหลี่ยมลูกฟัก", 0.80, 0.80, 1.20, 0, dict(grid=(3, 3), glass=0.9)),
                ("บานเปิด 4 บาน ลูกฟัก", 2.00, 1.50, 0.70, 4, dict(grid=(1, 4)))],
        "โมเดิร์น": [("บานเลื่อน 4 บาน", 2.40, 1.20, 0.90, 4, dict(slide=True)),
                    ("บานติดตายแนวนอนยาว", 2.40, 0.60, 1.50, 0, dict(glass=0.92)),
                    ("บานเลื่อน + ติดตาย", 1.80, 1.50, 0.60, 2, dict(slide=True, fixed=1)),
                    ("บานกระทุ้งคู่ + ติดตายบน", 1.20, 1.60, 0.50, 2, dict(transom=0.80)),
                    ("บานติดตายแนวตั้งแคบ", 0.40, 1.80, 0.40, 0, dict(glass=0.92)),
                    ("บานเปิดเดี่ยว + ติดตายข้าง", 1.20, 1.20, 0.90, 1, dict(side=0.60))],
        "ลอฟต์": [("บานติดตายตาราง 4x3", 1.60, 1.50, 0.60, 0, dict(grid=(4, 3), glass=0.9)),
                 ("บานกระทุ้งตาราง 3x2", 1.20, 1.00, 1.00, 2, dict(grid=(3, 2))),
                 ("บานเปิดคู่ตาราง 2x4", 1.20, 1.60, 0.50, 2, dict(grid=(2, 4))),
                 ("บานกระทุ้งแถบสูงตาราง", 1.80, 0.60, 1.60, 3, dict(grid=(2, 1))),
                 ("บานติดตายลอนลูกฟูก", 0.90, 1.20, 0.80, 0, dict(frost=True, glass=0.9)),
                 ("บานเลื่อนตาราง 3x3", 1.80, 1.20, 0.90, 2, dict(slide=True, grid=(3, 3)))],
        "คลาสสิก": [("บานเปิดคู่ลูกฟัก 3x3", 1.20, 1.30, 0.80, 2, dict(grid=(3, 3))),
                   ("บานเปิดคู่ทรงสูง + ช่องแสงบน", 1.20, 2.00, 0.40, 2, dict(grid=(2, 4), transom=0.45)),
                   ("บานเปิด 3 บาน (Bay)", 1.80, 1.40, 0.70, 3, dict(grid=(2, 3))),
                   ("บานกระทุ้งลูกฟัก 2x2", 0.80, 0.80, 1.20, 1, dict(grid=(2, 2))),
                   ("บานติดตายลูกฟัก 4x4", 1.20, 1.20, 0.90, 0, dict(grid=(4, 4), glass=0.9)),
                   ("บานเปิด 4 บาน ลูกฟัก", 2.40, 1.40, 0.70, 4, dict(grid=(2, 4)))],
        "ญี่ปุ่น-มูจิ": [("บานเลื่อนโชจิ 3x3", 1.50, 1.00, 0.90, 2, dict(slide=True, grid=(3, 3), frost=True)),
                       ("บานติดตายแถบต่ำ (มองสวน)", 1.80, 0.50, 0.30, 0, dict(glass=0.92)),
                       ("บานเลื่อนกระจกใส", 1.80, 1.20, 0.90, 2, dict(slide=True)),
                       ("บานกระทุ้งไม้แถบสูง", 1.20, 0.50, 1.60, 2, {}),
                       ("บานเปิดไม้ซี่ตั้ง", 0.90, 1.20, 0.80, 2, dict(grid=(3, 1))),
                       ("บานติดตายสี่เหลี่ยมโชจิ", 0.90, 0.90, 1.10, 0, dict(grid=(3, 3), frost=True, glass=0.9))],
        "ทรอปิคอล-บาหลี": [("บานเปิดไม้ 3 บานทรงสูง", 1.50, 1.80, 0.40, 3, dict(glass=0.7)),
                          ("บานเกล็ดไม้ระบายลม", 0.90, 1.20, 0.80, 2, dict(grid=(1, 8), glass=0.5)),
                          ("บานเปิดคู่ไม้กรุกระจก", 1.20, 1.20, 0.90, 2, dict(glass=0.7)),
                          ("บานเฟี้ยมไม้ 4 บาน", 2.40, 1.50, 0.60, 4, dict(glass=0.7)),
                          ("บานเปิดคู่ + ช่องลมบน", 1.20, 1.80, 0.50, 2, dict(glass=0.7, transom=0.40)),
                          ("บานกระทุ้งไม้กว้าง", 1.50, 0.80, 1.20, 2, dict(glass=0.7))],
        "ไทยประยุกต์": [("บานเปิดคู่ไม้สักลูกฟักครึ่งล่าง", 1.20, 1.40, 0.70, 2, dict(glass=0.5)),
                       ("บานเปิดคู่ทรงสูง + ช่องแสงบน", 1.20, 2.00, 0.40, 2, dict(glass=0.6, transom=0.45)),
                       ("บานเปิดคู่ลูกฟัก 2x3", 1.20, 1.20, 0.90, 2, dict(grid=(2, 3), glass=0.7)),
                       ("บานเฟี้ยม 4 บาน", 2.40, 1.40, 0.70, 4, dict(glass=0.6)),
                       ("ช่องลมลายไทยติดตาย", 1.20, 0.40, 2.00, 0, dict(grid=(6, 1), glass=0.6)),
                       ("บานเปิดคู่ห้องพระ", 1.00, 1.20, 0.90, 2, dict(glass=0.6))],
        "ห้องน้ำ-บริการ": [("บานเกล็ดกระจกฝ้า", 0.60, 0.60, 1.60, 1, dict(grid=(1, 6), frost=True)),
                          ("บานกระทุ้งกระจกฝ้า", 0.60, 0.60, 1.60, 1, dict(frost=True)),
                          ("บานเลื่อนครัว 2 บาน", 1.20, 0.80, 1.20, 2, dict(slide=True)),
                          ("ช่องระบายอากาศพัดลม", 0.40, 0.40, 2.00, 0, dict(glass=0.9)),
                          ("บานกระทุ้งแถบสูงห้องน้ำ", 0.90, 0.50, 1.70, 1, dict(frost=True)),
                          ("บานเลื่อนซักล้าง", 1.50, 1.00, 1.00, 2, dict(slide=True))],
    }
    for fam, cols in fams.items():
        for c in cols:
            for name, w, h, sill, n, ex in lay[fam]:
                ex = dict(ex)
                A(_wn(fam, name, w, h, sill, n, c, glass=ex.pop("glass", 0.85), **ex))
    # a wider size of the most used sets of each family, the bedroom size (1.50) — to two hundred
    for fam, cols in fams.items():
        for name, w, h, sill, n, ex in lay[fam][:4]:
            if len(out) >= 200:
                break
            ex = dict(ex)
            A(_wn(fam, name + " ขนาดใหญ่", round(w * 1.25, 2), h, sill, n, cols[0], glass=ex.pop("glass", 0.85),
                  **ex))
    return out[:200]


#: ประตูทางเข้าหลัก 20 แบบ (owner, 20 Dec, ข้อ 57: 20 photos of front-door sets — pivot leaves, double leaves with
#: side lights on one or both sides, a transom, glass grids, grooved and slatted faces, long pull bars). Extra
#: keys read by the 3D, the thumbnails and the BOQ: ``sides`` (2 = a side panel of width ``side`` on each side,
#: 1 = on the left, none = on the right as the older sets), ``side_kind`` (glass | grid | slit — a solid panel with a narrow glass strip | slat —
#: vertical slats), ``side_grid`` (columns × rows of a grid side light), ``transom_grid``, ``face`` (the solid
#: leaf's face: hgroove | vgroove | vglass — a glass slit up the leaf | chevron | pinstripe | panel),
#: ``handle`` ("bar": a long pull bar), ``pivot`` (a pivot leaf). Sizes are the usual sets; the user resizes.
ENTRANCE_FAMILY = "ประตูทางเข้าหลัก"


def _entrance_styles() -> list:
    F = ENTRANCE_FAMILY
    E = lambda name, w, h, leaves, colour, **kw: _d(F, name, w, h, leaves, colour, handle="bar", **kw)  # noqa: E731
    return [
        E("บานแกนหมุนไม้เซาะร่องตั้ง + ติดตายข้างกระจกเข้ม", 1.70, 2.60, 1, "teak", pivot=True, face="vgroove",
          side=0.45, sides=1, side_kind="slit"),
        E("บานแกนหมุนไม้เซาะร่องตั้ง + กระจกข้าง 2 ข้าง", 2.00, 2.70, 1, "teak", pivot=True, face="vgroove",
          side=0.35, sides=2, side_kind="glass"),
        E("บานแกนหมุนกว้างไม้ระแนงตั้ง + กระจกข้าง 2 ข้าง", 2.20, 2.80, 1, "wood", pivot=True, face="vgroove",
          side=0.40, sides=2, side_kind="glass"),
        E("บานเปิดคู่เซาะร่องนอน + ข้างและบนลูกฟักตาราง", 2.80, 2.80, 2, "teak", face="hgroove", side=0.50,
          sides=2, side_kind="grid", side_grid=(2, 6), transom=0.45, transom_grid=(10, 2)),
        E("บานเปิดคู่เซาะร่องนอน + กระจกข้าง 2 ข้าง", 2.80, 2.40, 2, "teak", face="hgroove", side=0.50, sides=2,
          side_kind="glass"),
        E("บานเปิด 4 บานกระจกลูกฟัก 3x4 ลูกฟักล่าง", 3.00, 2.40, 4, "wood", glass=0.75, grid=(3, 4)),
        E("บานเปิดคู่เซาะร่องนอน ช่องกระจกกลาง + ข้างตาราง", 3.00, 2.60, 2, "wood_dark", face="vglass", side=0.55,
          sides=2, side_kind="grid", side_grid=(2, 7)),
        E("บานเลื่อนไม้เซาะร่องตั้ง + ติดตายกระจกตาราง 4x5", 2.60, 2.30, 1, "teak", slide=True, face="vgroove",
          side=1.30, side_kind="grid", side_grid=(4, 5)),
        E("บานเปิดคู่เซาะร่องนอน + ช่องแสงบน + ข้างช่องกระจก", 2.80, 2.70, 2, "teak", face="hgroove", side=0.50,
          sides=2, side_kind="slit", transom=0.35),
        E("บานเปิดคู่สีดำ ช่องกระจกยาว + ข้างช่องกระจก", 2.80, 2.50, 2, "black", face="vglass", side=0.50, sides=2,
          side_kind="slit"),
        E("บานเปิดคู่สีดำเส้นเซาะ + ช่องแสงบน + ข้างช่องกระจก", 2.90, 2.80, 2, "black", face="pinstripe",
          side=0.55, sides=2, side_kind="slit", transom=0.30, transom_grid=(4, 1)),
        E("บานเปิดคู่ลายก้างปลา (เชฟรอน) + ข้างระแนง", 2.80, 2.40, 2, "wood_dark", face="chevron", side=0.50,
          sides=2, side_kind="slat"),
        E("บานเปิดคู่ระแนงตั้งช่องกระจกกลาง + กระจกข้างเข้ม", 2.80, 2.60, 2, "teak", face="vglass", side=0.45,
          sides=2, side_kind="glass", frost=True),
        E("บานเปิดคู่เส้นเซาะตั้ง-นอน + ข้างช่องกระจก", 2.80, 2.50, 2, "teak", face="pinstripe", side=0.55,
          sides=2, side_kind="slit"),
        E("บานเปิดคู่เซาะร่องนอน + ข้างไม้ช่องกระจก", 2.90, 2.40, 2, "teak", face="hgroove", side=0.60, sides=2,
          side_kind="slit"),
        E("บานเปิดคู่สีดำลายก้างปลา + ข้างกระจกและระแนง", 3.00, 2.40, 2, "black", face="chevron", side=0.60,
          sides=2, side_kind="slat"),
        E("บานเปิดเดี่ยวไม้ระแนงตั้ง + ติดตายกระจกเข้ม 3 ช่อง", 2.80, 2.60, 1, "teak", face="vgroove", side=1.80,
          side_kind="grid", side_grid=(3, 1), frost=True),
        E("บานเปิดคู่สีเทาลูกฟัก + กระจกข้าง 2 ข้าง", 2.60, 2.40, 2, "grey", face="panel", side=0.45, sides=2,
          side_kind="glass"),
        E("บานเปิดคู่ระแนงตั้ง ช่องกระจกกลาง + กระจกข้าง", 3.00, 2.50, 2, "wood", face="vglass", side=0.45,
          sides=2, side_kind="glass"),
        E("บานเปิดคู่ไม้สีเข้มระแนงตั้ง + กระจกข้าง 2 ข้าง", 2.80, 2.50, 2, "wood_dark", face="vgroove", side=0.40,
          sides=2, side_kind="glass"),
    ]


def side_panels(spec, w) -> list:
    """The side panels of a set as (offset from the left edge, width) in metres — one on the right (the old
    sets), on the left (``sides`` 1) or on both sides (``sides`` 2)."""
    sd = float(spec.get("side") or 0.0)
    if sd <= 0:
        return []
    n = int(spec.get("sides") or 0)
    if n == 2:
        return [(0.0, sd), (w - sd, sd)]
    if n == 1:
        return [(0.0, sd)]
    return [(w - sd, sd)]


def side_glass_area(spec, w, h) -> float:
    """m² of glass in the side lights and the transom of a set whose leaves are solid (the leaves' own glass is
    ``glass`` × the set)."""
    tr = float(spec.get("transom") or 0.0)
    a = tr * w if tr > 0 else 0.0
    kind = spec.get("side_kind", "glass")
    for _x, sw in side_panels(spec, w):
        hh = h - tr
        a += (0.14 * hh) if kind == "slit" else (0.0 if kind == "slat" else sw * hh)
    return a


for _i, _sp in enumerate(_door_styles(), start=101):
    OPENING_TYPES[f"D{_i}"] = _sp
for _i, _sp in enumerate(_entrance_styles(), start=301):
    OPENING_TYPES[f"D{_i}"] = _sp
for _i, _sp in enumerate(_window_styles(), start=101):
    OPENING_TYPES[f"W{_i}"] = _sp


def opening_sketch(spec) -> list:
    """The elevation of a type as boxes in 0..1 (x across, y up) for the
    picker's thumbnails: [(x0, y0, x1, y1, what)], what = frame | leaf |
    glass | fixed | arrow (slide) | swing (hinge side)."""
    out = [(0.0, 0.0, 1.0, 1.0, "frame")]
    h = float(spec.get("h", 2.0))
    w = float(spec.get("w", 1.0))
    top = 1.0 - float(spec.get("transom", 0.0)) / h
    left, right = 0.0, 1.0
    if spec.get("transom"):
        out.append((0.04, top + 0.02, 0.96, 0.96, "fixed"))
        if spec.get("transom_grid"):
            g = spec["transom_grid"]
            for i in range(1, int(g[0])):
                x = 0.04 + 0.92 * i / g[0]
                out.append((x - 0.006, top + 0.02, x + 0.006, 0.96, "bar"))
    for x, sw in side_panels(spec, w):
        a_, b_ = x / w, (x + sw) / w
        kind = spec.get("side_kind", "glass")
        a2, b2 = max(a_ + 0.02, 0.04), min(b_ - 0.02, 0.96)
        if kind in ("slit", "slat"):
            out.append((a2, 0.04, b2, top - 0.02, "leaf"))
            if kind == "slit":
                sw_ = min(0.14 / w, (b2 - a2) / 2)
                out.append(((b2 - sw_, 0.04, b2, top - 0.02) if x == 0.0 else (a2, 0.04, a2 + sw_, top - 0.02))
                           + ("fixed",))
            else:
                k_ = a2 + 0.03
                while k_ < b2 - 0.01:
                    out.append((k_ - 0.004, 0.04, k_ + 0.004, top - 0.02, "bar"))
                    k_ += 0.035
        else:
            out.append((a2, 0.04, b2, top - 0.02, "fixed"))
            if kind == "grid" and spec.get("side_grid"):
                g = spec["side_grid"]
                for i in range(1, int(g[0])):
                    xx = a2 + (b2 - a2) * i / g[0]
                    out.append((xx - 0.005, 0.04, xx + 0.005, top - 0.02, "bar"))
                for j in range(1, int(g[1])):
                    yy = 0.04 + (top - 0.06) * j / g[1]
                    out.append((a2, yy - 0.005, b2, yy + 0.005, "bar"))
        if x == 0.0:
            left = b_
        else:
            right = a_
    if spec.get("shape") in ("arch", "round"):
        # the curved windows: the painter draws the shape itself
        return [(0.0, 0.0, 1.0, 1.0, spec["shape"])]
    n = int(spec.get("leaves", 0))
    grid = spec.get("grid")

    def bars(x0, y0, x1, y1):
        if not grid:
            return
        for i in range(1, int(grid[0])):
            x = x0 + (x1 - x0) * i / grid[0]
            out.append((x - 0.006, y0, x + 0.006, y1, "bar"))
        for j in range(1, int(grid[1])):
            y = y0 + (y1 - y0) * j / grid[1]
            out.append((x0, y - 0.006, x1, y + 0.006, "bar"))
    if n == 0:
        out.append((0.04, 0.04, 0.96, top - 0.02, "fixed"))
        bars(0.04, 0.04, 0.96, top - 0.02)
        return out
    x_lo = max(left, 0.0) + 0.04 if left > 0 else 0.04
    lw = (right - x_lo - 0.04) / n
    fixed = int(spec.get("fixed", 0))
    face = spec.get("face")
    for k in range(n):
        x0 = x_lo + k * lw
        x1 = x0 + lw - 0.01
        what = "fixed" if k >= n - fixed else ("glass" if spec.get("glass") else "leaf")
        out.append((x0, 0.04, x1, top - 0.02, what))
        bars(x0, 0.04, x1, top - 0.02)
        if what == "leaf" and face in ("hgroove", "vgroove", "vglass", "pinstripe", "chevron"):
            out.extend(_face_lines(face, k, x0, x1, 0.04, top - 0.02))
        if what != "fixed":
            out.append((x0, 0.04, x1, top - 0.02,
                        "arrow" if spec.get("slide") else
                        ("swing_r" if k % 2 == 0 else "swing_l")))
    return out


def _face_lines(face, k, x0, x1, y0, y1) -> list:
    """The thumbnail lines of a front-door leaf's face (ข้อ 57)."""
    out = []
    if face == "hgroove":
        y = y0 + 0.06
        while y < y1 - 0.03:
            out.append((x0 + 0.01, y - 0.003, x1 - 0.01, y + 0.003, "bar"))
            y += 0.07
    elif face in ("vgroove", "vglass"):
        x = x0 + 0.02
        while x < x1 - 0.01:
            out.append((x - 0.003, y0 + 0.01, x + 0.003, y1 - 0.01, "bar"))
            x += 0.03
        if face == "vglass":
            cx = (x0 + x1) / 2
            out.append((cx - 0.02, y0 + 0.12, cx + 0.02, y1 - 0.10, "fixed"))
    elif face == "pinstripe":
        e, sg = (x0, 1) if k % 2 else (x1, -1)
        for off in (0.04, 0.06, 0.08):
            x = e + sg * off
            out.append((x - 0.003, y0 + 0.03, x + 0.003, y1 - 0.03, "bar"))
        for y in (0.45, 0.48, 0.51):
            out.append((x0 + 0.01, y - 0.003, x1 - 0.01, y + 0.003, "bar"))
    elif face == "chevron":
        # steps of a V (the painter draws boxes): short bars climbing to the meeting edge
        n = 8
        for i in range(n):
            y = y0 + (y1 - y0) * (i + 0.5) / n
            out.append((x0 + 0.01, y - 0.003, x1 - 0.01, y + 0.003, "bar"))
    return out


def opening_type(op) -> tuple[str, dict]:
    """``(code, spec)`` of an opening; old plans (no style) get the default
    of their kind."""
    kind = "window" if op.get("type") == "window" else "door"
    code = op.get("style")
    spec = OPENING_TYPES.get(code)
    if spec is None or spec["kind"] != kind:
        code = DEFAULT_STYLE[kind]
        spec = OPENING_TYPES[code]
    return code, spec


def grid_length(spec, w, h) -> float:
    """Metres of muntin bars (ลูกฟักกระจก) in one set — every glass pane's
    grid (the 3D's bars, both faces counted once)."""
    grid = spec.get("grid")
    tr = float(spec.get("transom") or 0.0)
    hh = h - tr
    out = 0.0
    sides = side_panels(spec, w)
    if grid:
        n = max(int(spec.get("leaves", 0)), 1)
        pw = (w - sum(sw for _x, sw in sides)) / n
        out += n * ((int(grid[0]) - 1) * hh + (int(grid[1]) - 1) * pw)
    g = spec.get("side_grid")
    if g and spec.get("side_kind") == "grid":
        for _x, sw in sides:
            out += (int(g[0]) - 1) * hh + (int(g[1]) - 1) * sw
    g = spec.get("transom_grid")
    if g and tr > 0:
        out += (int(g[0]) - 1) * tr + (int(g[1]) - 1) * w
    return out


def opening_extras(spec, w, h) -> str:
    """What a catalogue set carries beyond a plain one, for the BOQ basis."""
    out = []
    if spec.get("family"):
        out.append(f"ชุด{spec['family']}")
    if spec.get("colour") in ("black", "white", "grey"):
        out.append({"black": "สีดำ", "white": "สีขาว", "grey": "สีเทา"}[spec["colour"]])
    if spec.get("grid"):
        out.append(f"ลูกฟัก {spec['grid'][0]}x{spec['grid'][1]} ยาว {grid_length(spec, w, h):.2f} ม.")
    if spec.get("frost"):
        out.append("กระจกฝ้า/ลอนลูกฟูก")
    if spec.get("pivot"):
        out.append("บานแกนหมุน (Pivot) พร้อมชุดแกนหมุนพื้น-วงกบ")
    if spec.get("handle") == "bar":
        out.append("มือจับก้านยาว (Pull bar) สแตนเลส")
    faces = {"hgroove": "บานเซาะร่องแนวนอน", "vgroove": "บานเซาะร่อง/ระแนงแนวตั้ง", "vglass": "บานช่องกระจกยาว",
             "chevron": "บานลายก้างปลา (เชฟรอน)", "pinstripe": "บานเส้นเซาะตกแต่ง", "panel": "บานลูกฟัก"}
    if spec.get("face") in faces:
        out.append(faces[spec["face"]])
    sp = side_panels(spec, w)
    if sp:
        kinds = {"glass": "กระจก", "grid": "กระจกลูกฟัก", "slit": "ไม้ช่องกระจกแคบ", "slat": "ระแนงตั้ง"}
        out.append(f"ติดตายข้าง {len(sp)} ข้าง ({kinds.get(spec.get('side_kind', 'glass'), 'กระจก')}) "
                   f"กว้างข้างละ {sp[0][1]:.2f} ม.")
    if spec.get("shape") == "arch":
        out.append("วงกบโค้งครึ่งวงกลม + ปูนปั้นรอบโค้ง")
    elif spec.get("shape") == "round":
        out.append("วงกบกลม + ปูนปั้นรอบวง")
    return " · ".join(out)


def types_of(kind) -> list[tuple[str, dict]]:
    return [(c, s) for c, s in OPENING_TYPES.items() if s["kind"] == kind]


# ---------------------------------------------------------------------------
# Sanitary ware (ว480 2.6) — plan size w × d (m) and the 3D block height
# ---------------------------------------------------------------------------

#: code → (name, ว480 code, labour baht/ชุด, w, d, z0, height)
SANITARY = {
    "WC1": ("โถส้วมนั่งราบชนิดมีหม้อน้ำ พร้อมอุปกรณ์", "2.6.1", 461,
            0.40, 0.70, 0.0, 0.75),
    "WC2": ("โถส้วมนั่งยอง ชนิดราดน้ำ", "2.6.2", 154, 0.45, 0.60, 0.0, 0.15),
    "UR": ("โถปัสสาวะชายพร้อมวาล์วกด", "2.6.4", 461, 0.40, 0.35, 0.45, 0.60),
    "LV": ("อ่างล้างหน้าพร้อมอุปกรณ์ (ครบชุด)", "2.6.6", 461, 0.55, 0.45,
           0.65, 0.20),
    "BT": ("อ่างอาบน้ำพร้อมอุปกรณ์ แบบธรรมดา", "2.6.7", 1025, 1.50, 0.75,
           0.0, 0.55),
    "SH": ("ฝักบัวก้านแข็งพร้อมวาล์วเปิด-ปิด", "2.6.9", 174, 0.25, 0.20,
           1.90, 0.10),
    "SP": ("สายชำระพร้อมสต๊อปวาล์ว", "2.6.11", 72, 0.15, 0.10, 0.50, 0.15),
    "TP": ("ที่ใส่กระดาษชำระ (เจาะยึดสกรู)", "2.6.13", 72, 0.15, 0.10, 0.70,
           0.12),
    "SD": ("ที่ใส่สบู่ (เจาะยึดสกรู)", "2.6.15", 72, 0.15, 0.10, 1.10, 0.08),
    "TR": ("ราวแขวนผ้า (เจาะยึดสกรู)", "2.6.19", 72, 0.60, 0.08, 1.40, 0.05),
    "MR": ("กระจกเงาสำเร็จรูป (เจาะยึดสกรู)", "2.6.20", 72, 0.45, 0.04,
           1.20, 0.60),
    "GB": ("ราวจับคนพิการ (โถส้วม/อ่างล้างหน้า)", "2.6.22", 108, 0.70, 0.10,
           0.70, 0.05),
    "FD": ("ตะแกรงกรองผงพร้อมที่ดักกลิ่น", "2.6.25", 77, 0.10, 0.10, 0.0,
           0.01),
    "FT": ("ก๊อกน้ำล้างพื้น", "2.6.23", 26, 0.10, 0.10, 0.45, 0.10),
    "SK1": ("ซิงค์สแตนเลส 1 หลุมพร้อมก๊อกคอยาว (ครบชุด)", "2.6.31", 308,
            0.80, 0.50, 0.80, 0.10),
    "SK2": ("ซิงค์สแตนเลส 2 หลุมพร้อมก๊อกคอยาว (ครบชุด)", "2.6.30", 328,
            1.20, 0.50, 0.80, 0.10),
    "LV2": ("อ่างล้างหน้าวางบนเคาน์เตอร์ 2 อ่าง พร้อมเคาน์เตอร์หินและตู้ (ครบชุด)",
            "2.6.6", 461, 1.40, 0.55, 0.80, 0.15),
    "BT2": ("อ่างอาบน้ำตั้งพื้นทรงรี (Freestanding) พร้อมก๊อกตั้งพื้น", "2.6.7", 1025,
            1.60, 0.80, 0.0, 0.60),
}

#: decorations and screens drawn and modelled with the fittings but not
#: billed as sanitary ware (name, w, d, z0, height)
DECOR = {
    "GP": ("ฉากกั้นอาบน้ำกระจกนิรภัยใส 10 มม.", 0.90, 0.03, 0.0, 2.00),
    "PL": ("กระถางต้นไม้ประดับ", 0.40, 0.40, 0.0, 0.90),
    # furniture and appliances (the owner: «ห้องนอน รวมไปถึงเครื่องใช้ไฟฟ้า») —
    # shown in the plan and the 3D, never billed in the construction BOQ
    "BED": ("เตียงนอน 5 ฟุต พร้อมหัวเตียง", 1.60, 2.10, 0.0, 1.00),
    "BED1": ("เตียงเดี่ยว 3.5 ฟุต พร้อมหัวเตียง", 1.10, 2.05, 0.0, 0.95),
    "NS": ("โต๊ะข้างเตียง + โคมไฟ", 0.45, 0.40, 0.0, 0.55),
    "WR": ("ตู้เสื้อผ้า บานเปิด", 1.20, 0.60, 0.0, 2.00),
    "ARM": ("เก้าอี้นวม", 0.75, 0.75, 0.0, 0.80),
    "TB": ("โต๊ะข้าง", 0.50, 0.50, 0.0, 0.45),
    "TV": ("ทีวีติดผนัง 43\" + ตู้วางทีวี", 1.20, 0.40, 0.0, 1.30),
    "DK": ("โต๊ะทำงาน + เก้าอี้", 1.00, 0.55, 0.0, 0.75),
    "FR": ("ตู้เย็น 2 ประตู", 0.65, 0.65, 0.0, 1.70),
    "WM": ("เครื่องซักผ้าฝาหน้า", 0.60, 0.60, 0.0, 0.85),
}
# the owner (27 Nov): every room type its full set — the office, the meeting room, the
# recreation room and the hotel-style reception (shown, never billed in the construction BOQ)
DECOR.update({
    "PC": ("โต๊ะทำงานคอมพิวเตอร์ + จอ + เก้าอี้สำนักงาน + รางเดินสายไฟ", 1.40, 0.70, 0.0, 0.75),
    "COF": ("มุมกาแฟ: เคาน์เตอร์ + เครื่องชงกาแฟ + ตู้เย็นเล็ก", 1.20, 0.55, 0.0, 0.90),
    "SOF": ("โซฟา 3 ที่นั่ง", 2.00, 0.85, 0.0, 0.85),
    "CT": ("โต๊ะกลางรับแขก", 1.00, 0.55, 0.0, 0.40),
    "WCH": ("เก้าอี้นั่งรอ 3 ที่นั่ง", 1.70, 0.60, 0.0, 0.85),
    "BS": ("ชั้นหนังสือ / ตู้เอกสาร", 1.00, 0.35, 0.0, 1.90),
    "MT8": ("โต๊ะประชุม 8 ที่นั่ง พร้อมเก้าอี้ และช่องปลั๊ก/HDMI กลางโต๊ะ", 3.20, 2.10, 0.0, 0.75),
    "MT12": ("โต๊ะประชุม 12 ที่นั่ง พร้อมเก้าอี้ และช่องปลั๊ก/HDMI กลางโต๊ะ", 4.40, 2.30, 0.0, 0.75),
    "SCR": ("จอแสดงผล 86\" + ลำโพงซาวด์บาร์ + กล้องประชุมทางไกล", 2.40, 0.12, 0.0, 2.10),
    "PJ": ("โปรเจกเตอร์ติดเพดาน", 0.40, 0.35, 2.45, 0.20),
    "GT": ("โต๊ะพูล/โต๊ะเกม", 2.30, 1.30, 0.0, 0.80),
    "RCP": ("เคาน์เตอร์ต้อนรับ (แบบโรงแรม) + ผนังโลโก้ด้านหลัง", 3.00, 1.40, 0.0, 2.40),
    # the kitchen (owner, 27 Nov: «ห้องครัวด้วย สวยๆ»): a run of base cabinets under a stone top
    # with wall cabinets over it, the hob with its hood, the dining table
    "KB": ("ตู้ครัวล่าง + ท็อปหิน + ตู้แขวนด้านบน (ช่วง 0.60 ม.)", 0.60, 0.60, 0.0, 2.20),
    "HOB": ("เตาแก๊ส 2 หัวฝังท็อป + เครื่องดูดควัน + ตู้ล่าง", 0.80, 0.60, 0.0, 2.20),
    "MW": ("ตู้วางไมโครเวฟ/เตาอบ (สูง)", 0.60, 0.60, 0.0, 2.20),
    "DT": ("โต๊ะรับประทานอาหาร 4 ที่นั่ง พร้อมเก้าอี้", 1.30, 1.50, 0.0, 0.75),
    # ห้องอาบน้ำ (owner, 27 Nov): the shower's wet zone a step down behind a stone curb
    "WZ": ("โซนเปียกฝักบัว พื้นลดระดับ 5 ซม. ขอบหินกันน้ำ + รางระบายน้ำ", 1.20, 1.20, 0.0, 0.05),
    "BN": ("ม้านั่งไม้ในห้องอาบน้ำ + ชั้นวางผ้าเช็ดตัว", 1.00, 0.40, 0.0, 0.45),
    # ห้องน้ำแบบหรู (owner, 1 Dec «ห้องน้ำไม่หรู สร้างมาได้เลย แบบสวย»)
    "RSH": ("ชุดฝักบัวเรนชาวเวอร์ 10 นิ้ว ก้านติดเพดาน + ฝักบัวสายอ่อน + วาล์วผสมน้ำ (สีดำด้าน)", 0.30, 0.30, 0.0, 2.25),
    "LMR": ("กระจกเงาไฟ LED ขอบโค้ง พร้อมไฟผนังคู่", 1.20, 0.05, 1.00, 0.90),
    "TWR": ("ราวแขวนผ้าไฟฟ้า (อุ่นผ้า) แบบบันได", 0.55, 0.10, 0.45, 0.85),
    "NCH": ("ช่องวางของในผนังฝักบัว พร้อมไฟ LED", 0.60, 0.10, 1.10, 0.30),
    "RUG": ("พรมเช็ดเท้าหน้าอ่าง", 0.90, 0.55, 0.0, 0.01),
    "STL": ("เก้าอี้ไม้สักข้างอ่างอาบน้ำ + ถาดเทียน", 0.40, 0.40, 0.0, 0.45),
    # the palette's other rooms (owner, 7 Dec)
    "SB": ("ตู้ข้าง/ตู้โชว์ห้องอาหาร", 1.20, 0.45, 0.0, 0.85),
    "ALT": ("โต๊ะหมู่บูชา หมู่ 9 + ตั่งรอง", 1.20, 0.50, 0.0, 1.40),
    "SHF": ("ชั้นวางของเหล็ก 4 ชั้น", 1.20, 0.45, 0.0, 1.80),
    "CAR": ("รถยนต์นั่ง (ตำแหน่งจอด)", 1.80, 4.60, 0.0, 1.45),
    "OCH": ("ชุดโต๊ะเก้าอี้ระเบียง 2 ที่นั่ง", 1.20, 0.80, 0.0, 0.75),
})
#: the furniture / appliance codes (DECOR, not billed)
FURNITURE = ("BED", "BED1", "NS", "WR", "ARM", "TB", "TV", "DK", "FR", "WM",
             "PC", "COF", "SOF", "CT", "WCH", "BS", "MT8", "MT12", "SCR", "PJ", "GT", "RCP",
             "KB", "HOB", "MW", "DT", "WZ", "BN", "RSH", "LMR", "TWR", "NCH", "RUG", "STL",
             "SB", "ALT", "SHF", "CAR", "OCH")


class _Placer:
    """Lays furniture in a room ``w`` × ``d`` (local plan, corner at 0, 0): every piece back to a
    wall (or free in the middle), never over a door's way in (its width + 0.30 m, 1.0 m into the
    room) nor a tall piece in front of a window — the owner: «ไม่ให้ตรงกับประตูทางเข้าและหน้าต่าง»."""

    def __init__(self, w, d, openings, wall=0.08):
        self.w, self.d, self.wall = w, d, wall
        self.busy = []                               # (x0, y0, x1, y1, tall_only)
        self.walls_open = {"S": [], "N": [], "W": [], "E": []}
        for kind, ox, oy, ow in openings or []:
            side = min((("S", abs(oy)), ("N", abs(oy - d)), ("W", abs(ox)), ("E", abs(ox - w))),
                       key=lambda t: t[1])[0]
            c = ox if side in ("S", "N") else oy
            self.walls_open[side].append((kind, c, ow))
            half = ow / 2 + (0.15 if kind == "door" else 0.05)
            deep = 1.00 if kind == "door" else 0.60
            if side == "S":
                r = (c - half, 0.0, c + half, deep)
            elif side == "N":
                r = (c - half, d - deep, c + half, d)
            elif side == "W":
                r = (0.0, c - half, deep, c + half)
            else:
                r = (w - deep, c - half, w, c + half)
            self.busy.append(r + (kind != "door",))
        self.out = []

    def has_door(self, side):
        return any(k == "door" for k, _c, _w in self.walls_open[side])

    def free(self, r, tall):
        x0, y0, x1, y1 = r
        if x0 < self.wall - 1e-6 or y0 < self.wall - 1e-6 or x1 > self.w - self.wall + 1e-6 or \
                y1 > self.d - self.wall + 1e-6:
            return False
        for b in self.busy:
            if b[4] and not tall:
                continue                             # under a window sill: low pieces may stand
            if x0 < b[2] - 1e-6 and b[0] < x1 - 1e-6 and y0 < b[3] - 1e-6 and b[1] < y1 - 1e-6:
                return False
        return True

    def place(self, code, sides=("N", "E", "W", "S"), at=0.5, gap=0.0, clear=0.0, tall=None):
        """Back to the first wall of ``sides`` with room, as near ``at`` (fraction along it) as
        it goes; ``clear``: the free space kept in front of it. Returns (x, y) or None."""
        if code in DECOR:
            _n, pw, pd, z0, ph = DECOR[code]
        elif code in SANITARY:
            _n, _i, _r, pw, pd, z0, ph = SANITARY[code]
            pd = max(pd, 0.60) if code.startswith("SK") else pd     # a sink stands in a 0.60 counter
            if code == "BT2":                                        # the freestanding bath as modelled,
                pw, pd = 1.85, 1.05                                  # with its floor mixer
        else:
            return None
        tall = (z0 + ph > 1.0 and z0 < 1.0) if tall is None else tall
        for side in sides:
            along = side in ("S", "N")
            L = self.w if along else self.d
            cands = []
            k = 0.0
            while k <= L:
                cands.append(k)
                k += 0.05
            cands.sort(key=lambda v: abs(v - at * L))
            for c in cands:
                if along:
                    x0, x1 = c - pw / 2, c + pw / 2
                    y0, y1 = (self.wall + gap, self.wall + gap + pd) if side == "S" else \
                        (self.d - self.wall - gap - pd, self.d - self.wall - gap)
                    keep = (x0, y1, x1, y1 + clear) if side == "S" else (x0, y0 - clear, x1, y0)
                    cx, cy, dir_ = c, (y0 + y1) / 2, 0
                else:
                    y0, y1 = c - pw / 2, c + pw / 2
                    x0, x1 = (self.wall + gap, self.wall + gap + pd) if side == "W" else \
                        (self.w - self.wall - gap - pd, self.w - self.wall - gap)
                    keep = (x1, y0, x1 + clear, y1) if side == "W" else (x0 - clear, y0, x0, y1)
                    cx, cy, dir_ = (x0 + x1) / 2, c, 1
                if self.free((x0, y0, x1, y1), tall):
                    self.busy.append((x0, y0, x1, y1, False))
                    if clear > 0:
                        self.busy.append(keep + (False,))
                    self.out.append((code, round(cx, 3), round(cy, 3), dir_))
                    return cx, cy
        return None

    def centre(self, code, dir_=0, at=(0.5, 0.5)):
        """Free-standing (a meeting table, a game table) round ``at`` (fractions)."""
        if code not in DECOR:
            return None
        _n, pw, pd, _z, _h = DECOR[code]
        sx, sy = (pw, pd) if dir_ == 0 else (pd, pw)
        best = None
        for i in range(-12, 13):
            for j in range(-12, 13):
                cx, cy = self.w * at[0] + i * 0.05, self.d * at[1] + j * 0.05
                r = (cx - sx / 2, cy - sy / 2, cx + sx / 2, cy + sy / 2)
                if self.free(r, False):
                    dist = abs(i) + abs(j)
                    if best is None or dist < best[0]:
                        best = (dist, cx, cy, r)
        if best is None:
            return None
        self.busy.append(best[3] + (False,))
        self.out.append((code, round(best[1], 3), round(best[2], 3), dir_))
        return best[1], best[2]

    def ceiling(self, code, x, y, dir_=0):
        self.out.append((code, round(x, 3), round(y, 3), dir_))


def _quiet_sides(pl, order=("N", "E", "W", "S")):
    """The walls with no door first (the bed's head, the screen, the counter go there)."""
    return tuple(sorted(order, key=lambda sd: (pl.has_door(sd), order.index(sd))))


MASTER = ("ห้องนอนใหญ่", "ห้องนอนหลัก", "ห้องนอนมาสเตอร์", "ห้องนอนเจ้าของ")


def double_bed(name: str, w: float, d: float) -> bool:
    """A 5-ft bed: any bedroom 3 × 3 m and up, and the master bedroom whenever the bed and a 0.55 m way each
    side and 0.60 m at its foot fit (review 28 Dec: «ห้องนอนใหญ่» 2.80 × 3.00 got a single 3.5-ft bed)."""
    if w >= 3.0 and d >= 3.0:
        return True
    n = str(name or "")
    if any(n.startswith(m) for m in MASTER):
        a, b = sorted((float(w), float(d)))
        return a >= 1.60 + 0.55 * 2 - 1e-9 and b >= 2.10 + 0.60 - 1e-9
    return False


def furnish(name: str, w: float, d: float, openings=(), wall: float = 0.08) -> list:
    """The furniture of a room by its type (its name), clear of its doors and windows:
    [(code, x, y, dir)] from the room's corner. Each set only in its own room type —
    beds only in a bedroom, the office set only in an office … (owner, 27 Nov)."""
    n = str(name or "")
    if not holds_fixtures(n):                        # a hall, corridor, balcony, store …: left empty
        return []
    pl = _Placer(w, d, openings, wall)
    quiet = _quiet_sides(pl)
    if n.startswith("ห้องนอน"):
        big = double_bed(n, w, d)
        bed = "BED" if big else "BED1"
        head = quiet[0]
        p = pl.place(bed, (head,) + tuple(sd for sd in quiet if sd != head), clear=0.6, tall=True)
        if not p:
            # every wall has a door or a window: the bed's head under a window (low, its sill above),
            # still clear of every door's way in
            p = pl.place(bed, quiet, clear=0.6, tall=False)
        if not p and big:
            bed = "BED1"
            p = pl.place(bed, quiet, clear=0.6, tall=False)
        if p:
            _n, bw, _bd, _z, _h = DECOR[bed]
            for sgn in (-1, 1):                      # the bedside tables each side of the head
                side = pl.out[-1 if sgn < 0 else -1]
                (_c, bx, by, bdir) = [o for o in pl.out if o[0] == bed][0]
                if bdir == 0:
                    at = (bx + sgn * (bw / 2 + 0.25)) / w
                    pl.place("NS", (head,), at=at)
                else:
                    at = (by + sgn * (bw / 2 + 0.25)) / d
                    pl.place("NS", (head,), at=at)
                del side
        pl.place("WR", quiet[1:] + quiet[:1], at=0.15, clear=0.6)
        opp = {"N": "S", "S": "N", "E": "W", "W": "E"}[head]
        pl.place("TV", (opp,) + quiet, at=0.5)
        if big:
            pl.place("DK", quiet[1:] + quiet[:1], at=0.85, clear=0.5)
            pl.place("ARM", tuple(reversed(quiet)), at=0.1)
        return pl.out
    if n.startswith("ห้องทำงาน"):
        for at in (0.25, 0.75, 0.25, 0.75):
            if not pl.place("PC", quiet, at=at, clear=0.7):
                break
        pl.place("COF", tuple(reversed(quiet)), at=0.85)
        pl.place("BS", quiet, at=0.05)
        if pl.place("SOF", tuple(reversed(quiet)), at=0.4, clear=0.4):
            pl.centre("CT", at=(0.5, 0.5))
        pl.place("WCH", ("S", "W", "E", "N"), at=0.6)
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith("ห้องประชุม"):
        big = w * d >= 30.0 and max(w, d) >= 6.0
        tb = "MT12" if big else "MT8"
        long_x = w >= d
        if not pl.centre(tb, 0 if long_x else 1):
            pl.centre("MT8", 0 if long_x else 1)
        short = ("E", "W") if long_x else ("N", "S")
        side = next((sd for sd in short if not pl.has_door(sd)), short[0])
        pl.place("SCR", (side,), at=0.5, tall=False)
        pl.ceiling("PJ", w / 2 if long_x else w / 2, d / 2, 0 if long_x else 1)
        pl.place("COF", tuple(sd for sd in ("N", "S", "E", "W") if sd not in short), at=0.9)
        pl.place("PL", ("N", "S", "E", "W"), at=0.02)
        return pl.out
    if n.startswith("ห้องสันทนาการ"):
        pl.place("TV", quiet, at=0.5)
        if pl.place("SOF", tuple(reversed(quiet)), at=0.5, clear=0.45):
            pl.centre("CT", at=(0.5, 0.45))
        if w * d >= 18.0:
            pl.centre("GT", 0 if w >= d else 1, at=(0.5, 0.75))
        pl.place("BS", quiet[1:] + quiet[:1], at=0.1)
        pl.place("ARM", quiet[1:] + quiet[:1], at=0.8)
        pl.place("ARM", tuple(reversed(quiet)), at=0.15)
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith(("ห้องต้อนรับ", "ล็อบบี้", "โถงต้อนรับ")):
        pl.place("RCP", quiet, at=0.5, clear=0.9)
        if pl.place("SOF", tuple(reversed(quiet)), at=0.5, clear=0.45):
            pl.centre("CT", at=(0.5, 0.4))
        pl.place("WCH", tuple(reversed(quiet)), at=0.2)
        for _k in range(2):
            pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith(("ห้องอาบน้ำ", "อาบน้ำ")) and min(w, d) >= 1.6:
        return bathing_room_layout(w, d, wall, [(t_, x_, y_, w_) for t_, x_, y_, w_ in (openings or ())])
    if n.startswith(("ห้องอาบน้ำ", "อาบน้ำ")):
        # a bathing room without a WC: the shower in a stepped-down wet zone behind a glass
        # screen in one corner, the bath (freestanding when there is room) on the quiet wall,
        # the vanity with its mirror, a towel rail, a bench, a plant
        side = quiet[0]
        corner = 0.0 if side in ("N", "S") else 0.0
        if pl.place("WZ", (side,), at=0.02, tall=False):
            wz = pl.out[-1]
            # the shower set on the wall behind the wet zone, the drain in it
            sx_, sy_ = wz[1], wz[2]
            if side == "N":
                sy_ = d - wall - 0.10
            elif side == "S":
                sy_ = wall + 0.10
            elif side == "E":
                sx_ = w - wall - 0.10
            else:
                sx_ = wall + 0.10
            pl.out.append(("RSH", round(sx_, 3), round(sy_, 3), wz[3]))          # rain shower (luxury)
            nx_, ny_ = sx_, sy_
            if side in ("N", "S"):
                nx_ = sx_ + 0.40
            else:
                ny_ = sy_ + 0.40
            pl.out.append(("NCH", round(nx_, 3), round(ny_, 3), wz[3]))
            pl.out.append(("FD", wz[1], wz[2], wz[3]))
            # the glass screen along the wet zone's open side
            _c, wx, wy, wd = wz
            if wd == 0:
                pl.out.append(("GP", round(wx + 0.62, 3), wy, 1))
            else:
                pl.out.append(("GP", wx, round(wy + 0.62, 3), 0))
        bath = "BT2" if (w * d >= 5.0 and max(w, d) >= 2.3) else "BT"
        if pl.place(bath, (side,) + quiet[1:], at=0.6, clear=0.5, tall=False) and bath == "BT2":
            _c, bx_, by_, bd_ = pl.out[-1]
            pl.out.append(("RUG", round(bx_ + (0.0 if bd_ == 0 else (0.75 if bx_ < w / 2 else -0.75)), 3),
                           round(by_ + ((0.65 if by_ < d / 2 else -0.65) if bd_ == 0 else 0.0), 3), bd_))
            pl.place("STL", (side,) + quiet[1:], at=0.95, tall=False)
        lv = "LV2" if max(w, d) >= 3.0 else "LV"
        if pl.place(lv, quiet[1:] + quiet[:1], at=0.5, clear=0.6, tall=False):
            _c, lx, ly, ld = pl.out[-1]
            # the mirror on the wall over the basin
            if ld == 0:
                ly = wall + 0.02 if ly < d / 2 else d - wall - 0.02
            else:
                lx = wall + 0.02 if lx < w / 2 else w - wall - 0.02
            pl.out.append(("LMR", round(lx, 3), round(ly, 3), ld))               # LED mirror + sconces
        if not pl.place("TWR", quiet[1:] + quiet[:1], at=0.1, tall=False):
            pl.place("TR", quiet[1:] + quiet[:1], at=0.1, tall=False)
        pl.place("BN", tuple(reversed(quiet)), at=0.5)
        pl.place("PL", ("E", "W", "N", "S"), at=0.98)
        del corner
        return pl.out
    if n.startswith("ห้องครัว"):
        # one straight run on the quietest wall, as a kitchen designer lays it: the fridge at the
        # end, a cabinet, the sink (under the window is fine: low), cabinets, the hob, a tall unit
        side = quiet[0]
        along = side in ("S", "N")
        L = (w if along else d) - 2 * wall
        run = [("FR", 0.65), ("KB", 0.60), ("SK1", 0.80), ("KB", 0.60), ("HOB", 0.80), ("KB", 0.60),
               ("MW", 0.60)]
        while sum(r[1] for r in run) > L - 0.05 and len(run) > 3:
            run.pop(1 if run[1][0] == "KB" else -1)
        pos = wall + 0.02
        start = (L - sum(r[1] for r in run)) / 2 + wall
        pos = start
        for code, ln in run:
            at = (pos + ln / 2) / (w if along else d)
            # the wall cabinets / hood are tall: they keep off a window; the sink may stand under it
            pl.place(code, (side,), at=at, tall=False if code == "SK1" else None)
            pos += ln
        # a floor drain (ตะแกรงกรองผง + ที่ดักกลิ่น) in front of the sink — the grey water of the
        # sink and the floor run out through the drain system (wanic_mep: outside the building)
        for c_, sx_, sy_, sd_ in list(pl.out):
            if c_ == "SK1":
                fx_ = sx_ if side in ("N", "S") else (sx_ + (0.75 if side == "W" else -0.75))
                fy_ = sy_ if side in ("E", "W") else (sy_ + (0.75 if side == "S" else -0.75))
                pl.out.append(("FD", round(fx_, 3), round(fy_, 3), sd_))
        if w >= 2.8 and d >= 2.8:
            pl.centre("DT", 0 if w >= d else 1, at=(0.5, 0.45))
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith(("ห้องนั่งเล่น", "ห้องรับแขก")):
        pl.place("TV", quiet, at=0.5)
        if pl.place("SOF", tuple(reversed(quiet)), at=0.5, clear=0.45):
            pl.centre("CT", at=(0.5, 0.5))
        pl.place("ARM", quiet[1:] + quiet[:1], at=0.2)
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    # the rooms of the palette that had no set (owner, 7 Dec «ให้มีอุปกรณ์ในห้องที่คลิกวาง»)
    if n.startswith(("ห้องรับประทานอาหาร", "ห้องอาหาร")):
        pl.centre("DT", 0 if w >= d else 1)
        pl.place("SB", quiet, at=0.5)
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith("ห้องพระ"):
        pl.place("ALT", quiet, at=0.5, clear=0.9)
        pl.place("RUG", tuple(reversed(quiet)), at=0.5)
        return pl.out
    if n.startswith("ห้องเก็บของ"):
        for at in (0.2, 0.8, 0.2, 0.8):
            pl.place("SHF", quiet + tuple(reversed(quiet)), at=at, clear=0.7)
        return pl.out
    if n.startswith(("ที่จอดรถ", "โรงจอดรถ")):
        pl.centre("CAR", 0 if d >= w else 1)
        return pl.out
    if n.startswith("ระเบียง"):
        pl.place("OCH", quiet, at=0.5)
        pl.place("PL", ("E", "W", "N", "S"), at=0.02)
        return pl.out
    if n.startswith(("ห้องซักล้าง", "ซักล้าง", "ลานซักล้าง")):
        pl.place("WM", quiet, at=0.2)
        pl.place("SHF", quiet, at=0.8, clear=0.6)
        return pl.out
    return []


#: the room types that hold fixtures and furniture at all (owner, 8 Dec «ห้องที่มีอุปกรณ์ได้ มี ห้องนอน
#: ห้องน้ำ ห้องอาบน้ำ ห้องครัว ห้องประชุม ห้องรับประทานอาหาร ห้องนั่งเล่น ห้องนอนใหญ่ ห้องทำงาน ห้องซักล้าง
#: ห้องพระ ที่เหลือต้องเป็นห้องโล่ง ๆ ไม่มีอะไรวาง») — every other room (stair, hall, corridor, balcony,
#: store, car park …) is left empty
FIXTURE_ROOMS = ("ห้องนอน", "ห้องน้ำ", "ห้องอาบน้ำ", "ห้องครัว", "ห้องประชุม", "ห้องรับประทานอาหาร",
                 "ห้องอาหาร", "ห้องนั่งเล่น", "ห้องทำงาน", "ห้องซักล้าง", "ซักล้าง", "ห้องพระ")
#: the room types that get a furniture set by ``furnish`` (the bathrooms have their own layout)
FURNISHED = ("ห้องนอน", "ห้องครัว", "ห้องอาบน้ำ", "ห้องทำงาน", "ห้องประชุม", "ห้องนั่งเล่น",
             "ห้องรับประทานอาหาร", "ห้องอาหาร", "ห้องพระ")


def holds_fixtures(name) -> bool:
    """A room of this name may hold fixtures/furniture (``FIXTURE_ROOMS``); the rest stay empty."""
    return str(name or "").strip().startswith(FIXTURE_ROOMS)

#: The fittings «ชุดห้องน้ำมาตรฐาน» puts into a bathroom, with where along
#: the room (fractions of w, d) each goes.
BATHROOM_SET = [("WC1", 0.25, 0.80), ("SP", 0.08, 0.80), ("TP", 0.45, 0.92),
                ("LV", 0.75, 0.85), ("MR", 0.75, 0.97), ("SH", 0.80, 0.15),
                ("SD", 0.95, 0.30), ("TR", 0.30, 0.05), ("FD", 0.70, 0.30)]
KITCHEN_SET = [("SK1", 0.50, 0.88), ("FD", 0.50, 0.50)]


def bedroom_layout(w: float, d: float, wall: float = 0.08) -> list:
    """ห้องนอน as the owner's plan draws it: the bed's head on the far wall
    (a 5-ft bed, a 3.5-ft one in a small room) with a bedside table and
    lamp each side, the wardrobe against a side wall, the TV on the wall
    facing the bed, an armchair and side table by the window corner (when
    there is room). [(code, x, y, dir)] from the room's corner."""
    out = []
    big = w >= 3.0 and d >= 3.0
    bed, bw, bd = ("BED", 1.60, 2.10) if big else ("BED1", 1.10, 2.05)
    if w < bw + 0.6 or d < bd + 0.6:
        return out
    bx = w / 2 if w < 3.6 else w / 2 + 0.30                    # a little off the wardrobe
    out.append((bed, bx, d - wall - bd / 2, 0))
    for side in (-1, 1):
        nx = bx + side * (bw / 2 + 0.25)
        if wall + 0.22 < nx < w - wall - 0.22:
            out.append(("NS", nx, d - wall - 0.20, 0))
    if w >= 3.0 and bx - bw / 2 - 0.30 > 0.65:                 # wardrobe on the left wall
        out.append(("WR", wall + 0.30, d - wall - 0.70, 1))
    elif d >= bd + 1.4:                                         # or beside the door wall
        out.append(("WR", w - wall - 0.70, wall + 0.30, 0))
    if d >= bd + 1.2:
        out.append(("TV", bx, wall + 0.20, 0))
    if big and d >= bd + 1.6 and w >= 3.4:
        out.append(("ARM", wall + 0.50, wall + 0.55, 0))
        out.append(("TB", wall + 1.10, wall + 0.40, 0))
    return [(c, round(x, 3), round(y, 3), dr) for c, x, y, dr in out]


def bathroom_layout(w: float, d: float, wall: float = 0.08, ops=()) -> list:
    """``_bathroom_layout`` turned so no fitting stands in a door's way (owner, 30 Nov: «แก้ไข
    สุขภัณฑ์ให้ไม่ขวางประตู»): of the set as drawn, mirrored across the room, along it, or
    both — and, in a square room, the same along the other wall — the first that keeps every
    fitting out of each door's swing (its width + 10 cm, 0.85 m into the room). ``ops`` as
    ``furnish``: [(type, x, y, width)] on the room's edges, from its corner."""
    return inside(_turned(lambda w_, d_, wl_: _luxury(_bathroom_layout(w_, d_, wl_)), w, d, wall, ops), w, d)


#: half the footprint of a fitting (m) when its centre is kept inside the room (review 29 Dec «วัสดุที่โผล่ออกมา»)
_HALF = {"WC1": 0.22, "WC": 0.22, "LV": 0.22, "LV2": 0.28, "SH": 0.10, "RSH": 0.10, "BT2": 0.40, "FD": 0.08,
         "NCH": 0.12, "TWR": 0.30, "TR": 0.05, "PL": 0.18}


def inside(items, w, d) -> list:
    """Every fitting's centre pulled inside the room by its own half size (a wall-hung mirror / holder 2 cm) — no
    fitting through a wall, whatever the room's size (every model, review 29 Dec)."""
    out = []
    for code, x, y, dr in items:
        h = _HALF.get(code, 0.02)
        hx, hy = (h, 0.02) if code in ("MR", "SP", "TP", "GP") else (h, h)
        out.append((code, round(min(max(x, min(hx, w / 2)), max(w - hx, w / 2)), 3),
                    round(min(max(y, min(hy, d / 2)), max(d - hy, d / 2)), 3), dr))
    return out


def _turned(layout, w, d, wall, ops):
    """``layout(w, d, wall)`` mirrored / turned so no item stands in a door's swing."""
    doors = [(ox, oy, max(float(ow), 0.6)) for t, ox, oy, ow in ops or () if str(t) == "door"]
    # หน้าต่าง (owner, 2 Dec «สุขภัณฑ์หรือเฟอร์นิเจอร์ยังวางขวางประตูหรือหน้าต่าง»): nothing stands against a window
    wins = [(ox, oy, max(float(ow), 0.4)) for t, ox, oy, ow in ops or () if str(t) == "window"]
    cands = [layout(w, d, wall)]
    if abs(w - d) < 0.05:
        cands.append([(c, y, x, 1 - dr) for c, x, y, dr in layout(d, w, wall)])
    if not doors and not wins:
        return cands[0]
    low = {"FD", "RUG", "WZ"}                                  # flat on the floor: never in the way

    def zone_hits(items):
        n = 0
        for c, x, y, _dr in items:
            for ox, oy, ow in doors:
                if abs(oy) < 0.07 or abs(oy - d) < 0.07:          # a door on a wall along x
                    if abs(x - ox) < ow / 2 + 0.10 + 0.25 and abs(y - oy) < 0.85 + 0.20:
                        n += 10
                elif abs(x - ox) < 0.85 + 0.20 and abs(y - oy) < ow / 2 + 0.10 + 0.25:
                    n += 10
            if c in low:
                continue
            for ox, oy, ow in wins:                           # against the window's wall, within its width
                if abs(oy) < 0.07 or abs(oy - d) < 0.07:
                    if abs(x - ox) < ow / 2 + 0.15 and abs(y - oy) < 0.45:
                        n += 1
                elif abs(x - ox) < 0.45 and abs(y - oy) < ow / 2 + 0.15:
                    n += 1
        return n
    best = None
    for items in cands:
        for mx in (False, True):
            for my in (False, True):
                t = [(c, round(w - x, 3) if mx else x, round(d - y, 3) if my else y, dr) for c, x, y, dr in items]
                h = zone_hits(t)
                if best is None or h < best[0]:
                    best = (h, t)
                if h == 0:
                    return t
    return best[1]


def luxury_bath_layout(w: float, d: float, wall: float = 0.08) -> list:
    """ห้องอาบน้ำแบบหรู (owner, 1 Dec «ห้องน้ำไม่หรู สร้างมาได้เลย แบบสวย»), along the long wall:
    a walk-in shower at one end (stepped-down wet zone, rain shower, lit niche, drain, a glass
    screen), the freestanding bath on the back wall next to it with a teak stool and a mat, the
    vanity (two basins when long enough) with an LED mirror on the front wall, a heated towel
    ladder at the far end, a plant in the corner. [(code, x, y, dir)] from the room's corner."""
    long_x = w >= d
    L, S = (w, d) if long_x else (d, w)
    items = []

    def put(code, a, b, dr=0):
        items.append((code, a, b, dr))
    wet = 1.10 if S >= 1.8 else 0.95
    # the walk-in shower: across the end, its glass screen standing out into the room
    put("WZ", wet / 2 + wall / 2, S / 2, 1)
    put("RSH", wall + 0.10, S / 2, 1)
    put("NCH", wall + 0.05, min(S / 2 + 0.45, S - wall - 0.35), 1)
    put("FD", wet / 2, S / 2, 0)
    put("GP", wet + 0.02, S - wall - 0.45, 1)
    rest = L - wet - 0.10
    bath = rest >= 1.75 and S >= 1.9
    if bath:
        bx = wet + 0.10 + 0.82                                     # the bath on the back wall
        put("BT2", bx, S - wall - 0.45, 0)
        put("RUG", bx, S - wall - 0.45 - 0.75, 0)
        if L - (bx + 0.82) > 0.45:
            put("STL", bx + 0.82 + 0.25, S - wall - 0.30, 0)
    vanity = "LV2" if rest >= 1.60 else "LV"
    vw = 1.40 if vanity == "LV2" else 0.60
    vx = L - wall - 0.15 - vw / 2 if bath else wet + 0.10 + rest / 2
    if not bath:                                                   # the vanity on the back wall
        put(vanity, vx, S - wall - 0.25, 0)
        put("LMR", vx, S - wall - 0.02, 0)
        put("BN", vx, wall + 0.25, 0)
    else:                                                          # the vanity on the front wall
        put(vanity, vx, wall + 0.25, 0)
        put("LMR", vx, wall + 0.02, 0)
    put("TWR", L - wall - 0.05, S / 2 if bath else S - wall - 0.45, 1)
    put("PL", L - wall - 0.25, S - wall - 0.25 if not bath else wall + 0.25 + (0.6 if vx + vw / 2 > L - 0.6 else 0), 0)
    out = []
    for code, a, b_, dr in items:
        x, y = (a, b_) if long_x else (b_, a)
        out.append((code, round(x, 3), round(y, 3), dr if long_x else 1 - dr))
    return out


#: the bathroom set made luxurious (owner, 1 Dec): rain shower, heated towel ladder, LED mirror
#: over a double vanity, a lit niche by the shower and a plant
LUX_SWAP = {"SH": "RSH", "TR": "TWR"}


def _luxury(items) -> list:
    out = []
    lv2 = any(c == "LV2" for c, *_r in items)
    for c, x, y, dr in items:
        c2 = LUX_SWAP.get(c, c)
        if c == "MR" and lv2:
            c2 = "LMR"
        out.append((c2, x, y, dr))
        if c == "SH":                                             # a lit niche beside the shower
            out.append(("NCH", round(x + (0.40 if dr == 0 else 0.0), 3), round(y + (0.0 if dr == 0 else 0.40), 3), dr))
    return out


def bathing_room_layout(w: float, d: float, wall: float = 0.08, ops=()) -> list:
    return _turned(luxury_bath_layout, w, d, wall, ops)


def _bathroom_layout(w: float, d: float, wall: float = 0.08) -> list:
    """Fittings for a bathroom ``w`` × ``d`` (grid size, m), laid out along
    its long wall the way a designer would — the wet zone (shower behind a
    glass screen, or a freestanding bath when there is room) at one end,
    the WC in the middle with its spray and paper holder, the vanity (two
    basins on a long counter when it is long enough) with its mirror at
    the other end, a towel rail by the shower, a floor drain in the wet
    zone and, in a big room, a plant. [(code, x, y, dir)] from the room's
    corner; ``dir`` 0 = along x."""
    long_x = w >= d
    L, S = (w, d) if long_x else (d, w)
    back = S - wall                     # the long wall the fittings stand on
    items = []

    def put(code, along, depth_from_back, extra=None):
        items.append((code, along, back - depth_from_back, extra))
    if L < 2.0:
        # a small bathroom (review 29 Dec, 1.20 × 1.50 ม.: the WC stood through the outside wall): the WC on the long
        # wall at one end, the shower and its drain at the other, the basin on the wall across from the WC
        put("WC1", 0.40, 0.35)
        put("SP", 0.08, 0.05)
        put("TP", 0.75, 0.05)
        put("SH", L - 0.40, 0.10)
        put("FD", L - 0.40, 0.55)
        put("TR", L - 0.10, 0.04)
        items.append(("LV", min(L - 0.35, 0.40 + 0.60), wall + 0.25, "front"))
        items.append(("MR", min(L - 0.35, 0.40 + 0.60), wall + 0.02, "front"))
        return _swap_out(items, long_x)
    tub = L >= 3.4 and S >= 2.2
    wet = 1.90 if tub else 1.00 if L < 3.2 else 1.20
    if tub:
        put("BT2", wet / 2, 0.80 / 2 + 0.20)
        put("FD", wet / 2, 0.80 + 0.40)
    else:
        put("SH", wet / 2, 0.10)
        put("FD", wet / 2, 0.55)
        put("GP", wet + 0.02, 0.45, "screen")
    put("TR", wet / 2, -0.04 + (S - 2 * wall) if S > 1.6 else 0.04)
    rest = L - wet - 0.10
    vanity = "LV2" if rest >= 2.30 and S >= 1.6 else "LV"
    vw = 1.40 if vanity == "LV2" else 0.60
    wc_x = wet + 0.10 + max((rest - vw) / 2, 0.45)
    if vanity == "LV" and rest < 1.30:
        wc_x = wet + 0.10 + 0.40
    put("WC1", wc_x, 0.35)
    put("SP", wc_x - 0.35, 0.05)
    put("TP", wc_x + 0.35, 0.05)
    vx = L - vw / 2 - 0.05
    if vx - vw / 2 < wc_x + 0.45:                   # no room: the basin on the
        vx = wc_x                                   # opposite wall instead
        items.append((vanity, vx, wall + 0.30, "front"))
        items.append(("MR", vx, wall + 0.02, "front"))
    else:
        put(vanity, vx, (0.55 if vanity == "LV2" else 0.45) / 2)
        put("MR", vx, 0.02)
    if L >= 3.0 and S >= 1.8:
        put("PL", L - 0.30, S - 2 * wall - 0.30)
    return _swap_out(items, long_x)


def _swap_out(items, long_x) -> list:
    """(along, across) → (x, y) of the room; ``dir`` 0 along x."""
    out = []
    for code, a, b, extra in items:
        x, y = (a, b) if long_x else (b, a)
        dir_ = 0 if long_x else 1
        if extra == "screen":
            dir_ = 1 - dir_                         # the screen stands across
        out.append((code, round(x, 3), round(y, 3), dir_))
    return out


# ---------------------------------------------------------------------------
# Room finishes
# ---------------------------------------------------------------------------

#: room type → (floor recipe, wall tile recipe or "", tile height m, ceiling: True/False) — by the room's use
#: (owner, 16 Dec «เพิ่มวัสดุ ปูน + ปูกระเบื้อง และวัสดุที่เกี่ยวข้องกับการปูกระเบื้อง ในห้องแต่ละห้อง ตามการใช้งาน»):
#: the DRY PROCESS recipes of กรมบัญชีกลาง (กระเบื้อง + ปูนกาวซีเมนต์ + ยาแนว, ไม่รวมปูนทรายปรับระดับ) on their own
#: screed (:data:`SCREED`), anti-slip ceramic in the wet rooms, granite tiles in the living rooms, unglazed
#: clay tiles outside; the ห้องน้ำ tiled to 2.00 ม., the kitchen's counter wall to 0.60 ม.
ROOM_FINISH = {
    "ห้องน้ำ": ("9.61", "7.16", 2.00, True),
    "ห้องอาบน้ำ": ("9.61", "7.16", 2.00, True),
    "ห้องส้วม": ("9.61", "7.16", 2.00, True),
    "ห้องครัว": ("9.70", "7.16", 0.60, True),
    "ห้องซักล้าง": ("9.61", "7.16", 1.20, True),
    "ลานซักล้าง": ("9.61", "", 0.0, False),
    "ระเบียง": ("9.48", "", 0.0, False),
    "ชานพัก": ("9.48", "", 0.0, False),
    "ที่จอดรถ": ("9.3", "", 0.0, False),
    "ห้องนอน": ("9.72", "", 0.0, True),
    "ห้องนั่งเล่น": ("9.72", "", 0.0, True),
    "ห้องรับแขก": ("9.72", "", 0.0, True),
    "ห้องรับประทานอาหาร": ("9.72", "", 0.0, True),
    "ห้องทำงาน": ("9.71", "", 0.0, True),
    "โถง": ("9.72", "", 0.0, True),
    "ห้องเก็บของ": ("9.69", "", 0.0, True),
}
DEFAULT_FINISH = ("9.30", "", 0.0, True)
#: ปูนทรายปรับระดับ under a tile laid by the dry process (recipes 9.1 / 9.2): 4 cm in the wet rooms (the fall
#: to the floor drain), 3 cm elsewhere
SCREED = {"dry": "9.1", "wet": "9.2"}
WATERPROOF_TEXT = "กันซึมพื้นห้องน้ำ ซีเมนต์กันซึมชนิดยืดหยุ่น 2 ชั้น (พื้น + ผนังสูง 0.30 ม.)"
WATERPROOF_UP = 0.30
#: พื้นหลังคา ค.ส.ล. (ดาดฟ้า): the same flexible cement, over the whole slab (the roof-slab note of the
#: standard set: «หลังคาดาดฟ้า คสล. ทำระบบกันซึม ลาดเอียง 1:100 สู่ท่อระบายน้ำ»)
ROOF_WATERPROOF_TEXT = "กันซึมพื้นหลังคา ค.ส.ล. (ดาดฟ้า) ซีเมนต์กันซึมชนิดยืดหยุ่น 2 ชั้น"
#: tile colours the user picks (ห้องละสี, owner 16 Dec «ให้ผู้ใช้เลือกสีได้»): name → rgb of the 3-D
FLOOR_COLORS = {
    "ขาว": (0.95, 0.95, 0.93), "ขาวมุก": (0.93, 0.92, 0.88), "ครีม": (0.92, 0.87, 0.76),
    "เบจ": (0.84, 0.77, 0.65), "เทาอ่อน": (0.80, 0.80, 0.78), "เทา": (0.62, 0.62, 0.61),
    "เทาเข้ม": (0.38, 0.38, 0.38), "ดำ": (0.16, 0.16, 0.17), "ลายไม้โอ๊ค": (0.74, 0.58, 0.40),
    "ลายไม้วอลนัท": (0.47, 0.33, 0.22), "ลายหินอ่อนขาว": (0.91, 0.90, 0.88), "ลายหินทราย": (0.80, 0.72, 0.58),
    "ดินเผา": (0.72, 0.42, 0.28), "ฟ้า": (0.62, 0.78, 0.88), "เขียวเซจ": (0.66, 0.73, 0.62),
}
#: room type → (floor colour, wall tile colour) when the room has none of its own
ROOM_COLORS = {"ห้องน้ำ": ("เทาอ่อน", "ขาว"), "ห้องอาบน้ำ": ("เทาอ่อน", "ขาว"), "ห้องส้วม": ("เทาอ่อน", "ขาว"),
               "ห้องครัว": ("ครีม", "ขาว"), "ห้องซักล้าง": ("เทา", "ขาว"), "ลานซักล้าง": ("เทา", ""),
               "ระเบียง": ("ดินเผา", ""), "ชานพัก": ("ดินเผา", ""), "ที่จอดรถ": ("เทา", ""),
               "ห้องนอน": ("ลายไม้โอ๊ค", ""), "ห้องทำงาน": ("ลายไม้โอ๊ค", ""), "ห้องเก็บของ": ("เทา", "")}
DEFAULT_COLORS = ("ครีม", "ขาว")


def _use_of(table, name, default):
    for key, val in table.items():
        if name.startswith(key):
            return val
    return default


def is_dry_process(code) -> bool:
    """A floor recipe laid on its own screed (DRY PROCESS … ไม่รวมค่าปูนทรายปรับระดับ)."""
    from core import wanic_recipes2569 as RC
    rc = RC.find(code or "") or {}
    return "ไม่รวมค่าปูนทราย" in rc.get("name", "") or "DRY PROCESS" in rc.get("name", "")


def finish_of(room, default_floor=None, settings=None) -> dict:
    """The room's finishes: its own choices over its type's defaults
    (``default_floor`` replaces the floor of rooms with no type default):
    floor recipe, screed recipe ("" when the floor recipe carries its own levelling), waterproofing, wall
    tile recipe and height, ceiling, the floor and wall tile colours (``settings["floor_color"]`` the
    building's colour of the dry rooms)."""
    name = (room.get("name") or "").strip()
    base = DEFAULT_FINISH
    if default_floor:
        base = (default_floor,) + DEFAULT_FINISH[1:]
    base = _use_of(ROOM_FINISH, name, base)
    fl, wt, th, ce = base
    f = room.get("finish") or {}
    floor = f.get("floor", fl)
    wet = any(w in name for w in ("ห้องน้ำ", "ห้องอาบน้ำ", "ส้วม", "ซักล้าง"))
    screed = f.get("screed", (SCREED["wet"] if wet else SCREED["dry"]) if is_dry_process(floor) else "")
    fc, wc = _use_of(ROOM_COLORS, name, DEFAULT_COLORS)
    own_fc = (settings or {}).get("floor_color") if not wet else None
    return {"floor": floor, "wall_tile": f.get("wall_tile", wt),
            "tile_h": float(f.get("tile_h", th)),
            "ceiling": bool(f.get("ceiling", ce)),
            "screed": screed, "waterproof": bool(f.get("waterproof", wet and name.startswith(("ห้องน้ำ", "ห้องอาบน้ำ", "ห้องส้วม")))),
            "floor_color": f.get("floor_color") or own_fc or fc,
            "wall_color": f.get("wall_color") or wc or "ขาว"}


def tile_size(code) -> float:
    """The side (m) of a recipe's tile, from its name (12"x12" → 0.30 m; 30 x 60 ซม. → 0.30), 0 when none."""
    from core import wanic_recipes2569 as RC
    name = (RC.find(code or "") or {}).get("name", "")
    s = _inches(name)
    if s:
        return round(s * 0.0254, 3)
    m = re.search(r"(\d+)\s*x\s*(\d+)\s*ซม", name)
    return float(m.group(1)) / 100 if m else 0.0


def _inches(name) -> float:
    m = re.search(r'(\d+)\s*"\s*x\s*(\d+)', name or "")
    return float(m.group(1)) if m else 0.0


def floor_labour_code(recipe_code, name) -> str:
    """ว480 2.4 row for a floor recipe (by its tile size)."""
    if recipe_code in ("9.3", "9.4", "9.5", "9.6"):
        return "2.4.1"
    if "แกรนิตโต้" in (name or ""):
        return "2.4.8b" if _inches(name) >= 18 else "2.4.8"
    s = _inches(name)
    if s and s <= 4:
        return "2.4.6"
    if s and s <= 6:
        return "2.4.6b"
    if s >= 18:
        return "2.4.6d"
    return "2.4.6c"


def wall_tile_labour_code(name) -> str:
    """ว480 2.3.1.3 row for a wall tile recipe."""
    s = _inches(name)
    if s and s <= 6:
        return "2.3.1.3b"
    if s >= 18:
        return "2.3.1.3c"
    return "2.3.1.3a"


# ---------------------------------------------------------------------------
# Roof coverings (หลักเกณฑ์ 4.2 ข้อ 1, ว480 2.1)
# ---------------------------------------------------------------------------

#: code → spec. ``eff`` is the covering one piece gives after the side and
#: end laps (width, length in m) — pieces per m² = 1 / (w × l), as the
#: criteria say (หักความกว้างที่ซ้อนทับตามคู่มือผู้ผลิต); ``cap`` the
#: effective length of one ridge/hip cap; ``lab`` the ว480 rows (area,
#: ridge/hip caps, verge caps) and ``color`` the 3D colour.
ROOF_TILES = {
    "R1": dict(name="กระเบื้องคอนกรีต (ลอนสเปน) 33×42 ซม.",
               size=(0.33, 0.42), eff=(0.30, 0.32), cap=1 / 3.3,
               cap_name="ครอบสันโค้ง/ครอบตะเข้สัน กระเบื้องคอนกรีต",
               lab=("2.1.3", "2.1.3r", "2.1.3v"), color=(0.62, 0.30, 0.22),
               wave=("s", 0.30, 0.045, 0.32, 0.02), verge=0.333,
               unit="แผ่น"),
    "R2": dict(name="กระเบื้องคอนกรีต (ลอนเรียบ/ผิวเรียบ) 33×42 ซม.",
               size=(0.33, 0.42), eff=(0.30, 0.32), cap=1 / 3.3,
               cap_name="ครอบสันโค้ง/ครอบตะเข้สัน กระเบื้องคอนกรีต",
               lab=("2.1.3", "2.1.3r", "2.1.3v"), color=(0.35, 0.36, 0.40),
               wave=("sin", 0.30, 0.012, 0.32, 0.02), verge=0.333,
               unit="แผ่น"),
    "R3": dict(name="กระเบื้องไฟเบอร์ซีเมนต์ลอนคู่ 0.50×1.20 ม.",
               size=(0.50, 1.20), eff=(0.44, 1.00), cap=0.25,
               cap_name="ครอบสันปรับมุม กระเบื้องลอนคู่",
               lab=("2.1.1", "2.1.1r", "2.1.1r"), color=(0.62, 0.62, 0.60),
               wave=("sin", 0.177, 0.05, 1.00, 0.008), verge=0.50,
               unit="แผ่น"),
    "R4": dict(name="กระเบื้องไฟเบอร์ซีเมนต์ลอนคู่ 0.50×1.50 ม.",
               size=(0.50, 1.50), eff=(0.44, 1.30), cap=0.25,
               cap_name="ครอบสันปรับมุม กระเบื้องลอนคู่",
               lab=("2.1.1", "2.1.1r", "2.1.1r"), color=(0.62, 0.62, 0.60),
               wave=("sin", 0.177, 0.05, 1.30, 0.008), verge=0.50,
               unit="แผ่น"),
    "R5": dict(name="กระเบื้องไฟเบอร์ซีเมนต์ลอนเล็ก 0.54×1.20 ม.",
               size=(0.54, 1.20), eff=(0.47, 1.00), cap=0.25,
               cap_name="ครอบสันปรับมุม กระเบื้องลอนเล็ก",
               lab=("2.1.1", "2.1.1r", "2.1.1r"), color=(0.66, 0.64, 0.60),
               wave=("sin", 0.0775, 0.018, 1.00, 0.006), verge=0.50,
               unit="แผ่น"),
    "R6": dict(name="กระเบื้องดินเผาเคลือบเซรามิค 30×40 ซม.",
               size=(0.30, 0.40), eff=(0.26, 0.31), cap=0.30,
               cap_name="ครอบสัน/ครอบตะเข้สัน กระเบื้องเซรามิค",
               lab=("2.1.7", "2.1.7r", "2.1.7v"), color=(0.55, 0.18, 0.15),
               wave=("s", 0.26, 0.04, 0.31, 0.018), verge=0.333,
               unit="แผ่น"),
    "R7": dict(name="หลังคาเหล็กรีดลอน (Metal Sheet) 0.35 มม.",
               size=(0.76, 1.00), eff=(0.76, 1.00), cap=1.00,
               cap_name="ครอบสัน/ครอบข้าง (Flashing) เหล็กรีดลอน",
               lab=("2.1.8", "2.1.8f", "2.1.8f"), color=(0.20, 0.33, 0.45),
               wave=("trap", 0.19, 0.025, 0.0, 0.0), verge=1.0,
               unit="ตร.ม."),
}
DEFAULT_TILE = "R1"


def roof_tile(s) -> tuple[str, dict]:
    code = (s or {}).get("tile") or DEFAULT_TILE
    if code not in ROOF_TILES:
        code = DEFAULT_TILE
    return code, ROOF_TILES[code]


#: pieces per m² as the makers' manuals state them (where they publish a
#: round figure); the rest from the effective cover of one piece
MAKER_PER_M2 = {"R1": 10.0, "R2": 10.0}


def maker_per_m2(spec, code=None) -> float:
    """Pieces per m² for a roofing by its maker's manual (0 for roofing
    sold by the m²)."""
    if spec.get("unit") == "ตร.ม.":
        return 0.0
    if code is None:
        code = next((k for k, v in ROOF_TILES.items() if v is spec), None)
    if code in MAKER_PER_M2:
        return MAKER_PER_M2[code]
    w, l = spec["eff"]
    return round(1.0 / (w * l), 2)


def maker_note(spec, code=None) -> str:
    """One line of the maker's laying data for the roofing."""
    w, l = spec["eff"]
    per = maker_per_m2(spec, code)
    if not per:
        return f"ขายเป็น ตร.ม. · ความกว้างใช้งาน {w * 100:.0f} ซม. · ระยะแป {l * 100:.0f} ซม."
    return (f"ตามคู่มือผู้ผลิต {per:g} แผ่น/ตร.ม. · ขนาดแผ่น {spec['size'][0] * 100:.0f}×"
            f"{spec['size'][1] * 100:.0f} ซม. · ความกว้างใช้งาน {w * 100:.0f} ซม. · "
            f"ระยะแป/ระยะซ้อน {l * 100:.0f} ซม.")


def tiles_per_m2(spec, s=None) -> float:
    """Pieces per m² of slope: the user's figure, else the maker's."""
    own = float((s or {}).get("tiles_m2") or 0)
    if own > 0:
        return own
    per = maker_per_m2(spec)
    if per:
        return per
    w, l = spec["eff"]
    return 1.0 / (w * l)


#: Colours of the 3D parts (RGB 0–1).
COLORS = {
    "wood": (0.55, 0.36, 0.20), "wood_dark": (0.40, 0.25, 0.14),
    "teak": (0.66, 0.40, 0.17), "teak_dark": (0.45, 0.25, 0.10),
    "pvc": (0.93, 0.92, 0.88), "alu": (0.78, 0.80, 0.82),
    "glass": (0.80, 0.90, 0.92), "concrete": (0.80, 0.80, 0.78),   # glass: soft pale aqua
    "metal": (0.30, 0.30, 0.32), "fascia": (0.95, 0.95, 0.93),
    "sanitary": (0.97, 0.97, 0.97),
    "black": (0.13, 0.13, 0.14), "white": (0.95, 0.95, 0.94), "grey": (0.45, 0.47, 0.49),
}


#: Tile colours a concrete / ceramic roof is usually sold in (RGB 0–1).
TILE_COLORS = {
    "แดงอิฐ": (0.70, 0.30, 0.20), "ส้มอิฐ": (0.84, 0.46, 0.30),
    "ส้มอำพัน": (0.80, 0.45, 0.20), "น้ำตาลไม้": (0.45, 0.27, 0.13),
    "แดงเลือดหมู": (0.48, 0.13, 0.10), "ครีมทราย": (0.86, 0.75, 0.56),
    "ขาวประกาย": (0.86, 0.83, 0.77), "เขียวหยก": (0.56, 0.68, 0.50),
    "เขียวมรกต": (0.33, 0.55, 0.35), "เทาดำ": (0.30, 0.31, 0.34), "เทาอ่อน": (0.80, 0.81, 0.82),
    "เขียวเซจ": (0.72, 0.86, 0.82), "น้ำตาลเทา": (0.58, 0.50, 0.47),
    "เทาถ่าน": (0.40, 0.41, 0.43), "น้ำตาลช็อกโกแลต": (0.36, 0.22, 0.19),
    "ตามวัสดุ": None,
}


def tile_color(s):
    _c, spec = roof_tile(s)
    return TILE_COLORS.get((s or {}).get("tile_color") or "ตามวัสดุ") \
        or spec["color"]


#: Roof accessories (SCG / CPAC style pieces): key → Thai name.
ACCESSORIES = {
    "ridge": "ครอบสันโค้ง", "verge": "ครอบข้าง",
    "gable_end": "ครอบโค้งปิดจั่ว", "verge_end": "ครอบข้างปิดชาย",
    "hip_end": "ครอบโค้งหางมน", "two_way": "ครอบโค้งสองทาง",
    "three_way": "ครอบโค้งสามทาง", "four_way": "ครอบโค้งสี่ทาง",
}
