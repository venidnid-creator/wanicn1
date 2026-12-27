# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สีทาบ้าน (owner, 17 Dec «ทาสีให้เหมือนกับรูปต้นฉบับ … เพื่อความเป็นมืออาชีพ» · «คุณทาสีมาได้เลย … ให้สีเข้ากับ
ทรงบ้าน หวาน ๆ บ้าง แข็ง ๆ บ้าง» · «และคิดค่า Boq ด้วย ทุกหลัง»).

A paint scheme is the colour of the outside walls, of the band along their foot (แถบสีฐานผนัง), of the
boards (fascia, barge, soffit), and of the inside walls — each with its Thai name, so the picture of the
house, the 3-D model and the BOQ name the same colours. Every sample house gets one (``settings["paint"]``)
that suits its style: soft pastels (หวาน) for the Muji, Nordic, cottage, classic … houses, strong two-tones
(เข้ม) for the modern and wood-shed ones, either for the rest — picked by the house's code, so neighbouring
houses of one style are not all one colour and the same house is always the same colour.
"""
from __future__ import annotations

import zlib

#: key: (name, mood, (wall, wall name), (accent, accent name), (trim, trim name), (inside, inside name))
SCHEMES = {
    "S1": ("ชมพูกุหลาบพาสเทล", "หวาน", ((0.96, 0.86, 0.84), "ชมพูกุหลาบอ่อน"), ((0.78, 0.58, 0.56), "ชมพูกุหลาบเข้ม"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "S2": ("ฟ้าพาสเทล", "หวาน", ((0.82, 0.90, 0.95), "ฟ้าอ่อน"), ((0.45, 0.60, 0.72), "ฟ้าหม่น"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    "S3": ("เขียวมิ้นต์", "หวาน", ((0.84, 0.93, 0.87), "เขียวมิ้นต์"), ((0.42, 0.62, 0.52), "เขียวเซจ"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "S4": ("ครีมวานิลลา", "หวาน", ((0.98, 0.93, 0.78), "ครีมวานิลลา"), ((0.70, 0.54, 0.36), "น้ำตาลคาราเมล"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "S5": ("ม่วงลาเวนเดอร์", "หวาน", ((0.89, 0.86, 0.94), "ม่วงลาเวนเดอร์"), ((0.55, 0.50, 0.66), "ม่วงหม่น"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    "S6": ("ส้มพีช", "หวาน", ((0.98, 0.87, 0.78), "ส้มพีช"), ((0.78, 0.50, 0.36), "ส้มอิฐ"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "K1": ("ขาว-เทาถ่าน", "เข้ม", ((0.95, 0.95, 0.94), "ขาว"), ((0.25, 0.26, 0.28), "เทาถ่าน"),
           ((0.25, 0.26, 0.28), "เทาถ่าน"), ((0.98, 0.98, 0.97), "ขาว")),
    "K2": ("เทาซีเมนต์-ดำ", "เข้ม", ((0.64, 0.65, 0.65), "เทาซีเมนต์"), ((0.16, 0.16, 0.17), "ดำด้าน"),
           ((0.16, 0.16, 0.17), "ดำด้าน"), ((0.96, 0.96, 0.95), "ขาวควันบุหรี่")),
    "K3": ("น้ำเงินกรมท่า-ขาว", "เข้ม", ((0.22, 0.29, 0.42), "น้ำเงินกรมท่า"), ((0.95, 0.95, 0.94), "ขาว"),
           ((0.95, 0.95, 0.94), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    "K4": ("เขียวป่า-ขาว", "เข้ม", ((0.26, 0.38, 0.31), "เขียวป่า"), ((0.94, 0.92, 0.87), "ขาวควันบุหรี่"),
           ((0.94, 0.92, 0.87), "ขาวควันบุหรี่"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "K5": ("ดินเผา-ครีม", "เข้ม", ((0.70, 0.41, 0.29), "ดินเผา"), ((0.94, 0.89, 0.79), "ครีม"),
           ((0.94, 0.89, 0.79), "ครีม"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    "K6": ("เทาเข้ม-ขาว", "เข้ม", ((0.38, 0.39, 0.41), "เทาเข้ม"), ((0.95, 0.95, 0.94), "ขาว"),
           ((0.95, 0.95, 0.94), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    # มินิมอลขาว-ไม้ (owner, 17 Dec «สีให้โดดเด่น»): bright white walls, the boards and soffits wood-look in the
    # kit's wood, so the wood stands out against the white as the pictures
    "W1": ("ขาว-ไม้สัก", "โดดเด่น", ((0.98, 0.98, 0.97), "ขาวสว่าง"), ((0.30, 0.31, 0.33), "เทาถ่าน"),
           ((0.74, 0.42, 0.18), "ลายไม้สัก"), ((0.98, 0.98, 0.97), "ขาว")),
    "W2": ("ขาว-ไม้โอ๊ค", "โดดเด่น", ((0.98, 0.98, 0.97), "ขาวสว่าง"), ((0.30, 0.31, 0.33), "เทาถ่าน"),
           ((0.82, 0.56, 0.30), "ลายไม้โอ๊ค"), ((0.98, 0.98, 0.97), "ขาว")),
    # the sets of 20–21 Dec (owner's pictures): the grey-white minimal (AP style), the dark lean-to cabin and the
    # white gable with the arched window (T16A)
    "G1": ("เทา-ขาว", "โดดเด่น", ((0.60, 0.61, 0.63), "เทาซีเมนต์"), ((0.30, 0.31, 0.33), "เทาถ่าน"),
           ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    "G2": ("ขาว-เทาเข้ม", "โดดเด่น", ((0.95, 0.95, 0.94), "ขาว"), ((0.40, 0.41, 0.44), "เทาเข้ม"),
           ((0.40, 0.41, 0.44), "เทาเข้ม"), ((0.98, 0.98, 0.97), "ขาว")),
    "C1": ("เทาเข้มลายหิน-ดำ", "เข้ม", ((0.43, 0.44, 0.46), "เทาเข้มลายหิน"), ((0.14, 0.14, 0.15), "ดำด้าน"),
           ((0.14, 0.14, 0.15), "ดำด้าน"), ((0.97, 0.97, 0.96), "ขาว")),
    "T1": ("ขาว-ไม้โอ๊ค จั่วขาว", "โดดเด่น", ((0.98, 0.98, 0.97), "ขาวสว่าง"), ((0.82, 0.56, 0.30), "ลายไม้โอ๊ค"),
           ((0.98, 0.98, 0.97), "ขาวสว่าง"), ((0.98, 0.98, 0.97), "ขาว")),
    # the sets of 27 Dec (the owner's pictures «สีให้เหมือนต้นฉบับ»)
    "GW1": ("ขาว-ไม้น้ำตาลอ่อน จั่วซ้อน", "โดดเด่น", ((0.97, 0.97, 0.96), "ขาว"), ((0.97, 0.97, 0.96), "ขาว"),
            ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
    "MW1": ("ขาวนวล-ไม้น้ำตาลส้ม", "โดดเด่น", ((0.97, 0.96, 0.93), "ขาวนวล"), ((0.80, 0.58, 0.42), "น้ำตาลส้มลายไม้"),
            ((0.80, 0.58, 0.42), "น้ำตาลส้มลายไม้"), ((0.98, 0.96, 0.93), "ขาวนวล")),
    # พูลวิลล่าตัวยู (owner 27 Dec): white walls and boards, a light grey plinth
    "UP1": ("ขาว พูลวิลล่า", "โดดเด่น", ((0.97, 0.97, 0.96), "ขาว"), ((0.78, 0.78, 0.77), "เทาอ่อน"),
            ((0.97, 0.97, 0.96), "ขาว"), ((0.98, 0.98, 0.97), "ขาว")),
}
#: the schemes a style of the 20–21 Dec sets always wears (its pictures)
STYLE_POOLS = {"greywhite": ("G1", "G2"), "darkcabin": ("C1",), "t16": ("T1",), "upool": ("UP1",)}
#: the scheme of each facade kit of wanic_minimal (the wood of the walls and the boards one tone)
KIT_SCHEME = {"WS": "W1", "WO": "W2", "T16": "T1", "GW": "GW1", "MW": "MW1", "SW": "MW1"}
SWEET = tuple(k for k, v in SCHEMES.items() if v[1] == "หวาน")
STRONG = tuple(k for k, v in SCHEMES.items() if v[1] == "เข้ม")
#: the styles that take soft colours, and those that take strong ones (the rest take either)
SWEET_STYLES = ("muji", "nordic", "mint", "cottage", "chapel", "classic", "mediterranean")
STRONG_STYLES = ("modern", "woodshed", "colonial")
#: a public building (a temple, an office, the DPT's designs) keeps to calm colours
PUBLIC = ("K1", "S4", "K6", "S2")
#: the height of the band along the foot of the outside walls, from the ground floor
PLINTH_H = 0.45


def scheme_for(style, code, public=False) -> str:
    """The scheme of a house of ``style`` with the code (or name) ``code``."""
    if style == "whitewood" and not public:
        pool = ("W1", "W2")
        return pool[zlib.crc32(str(code).encode("utf-8")) % len(pool)]
    if style in STYLE_POOLS and not public:
        pool = STYLE_POOLS[style]
        return pool[zlib.crc32(str(code).encode("utf-8")) % len(pool)]
    pool = PUBLIC if public else SWEET if style in SWEET_STYLES else STRONG if style in STRONG_STYLES \
        else SWEET + STRONG
    return pool[zlib.crc32(str(code).encode("utf-8")) % len(pool)]


def scheme(s) -> dict | None:
    """{"key", "name", "mood", "wall", "wall_name", "accent", …} of the settings ``s`` (None: none chosen)."""
    k = (s or {}).get("paint")
    v = SCHEMES.get(k)
    if v is None:
        return None
    name, mood, (w, wn), (a, an), (t, tn), (i, inn) = v
    return {"key": k, "name": name, "mood": mood, "wall": w, "wall_name": wn, "accent": a, "accent_name": an,
            "trim": t, "trim_name": tn, "inside": i, "inside_name": inn}


def label(k) -> str:
    v = SCHEMES[k]
    return f"{v[0]} ({v[1]})"
