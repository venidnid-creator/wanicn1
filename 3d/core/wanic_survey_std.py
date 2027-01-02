# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""มาตรฐานและกฎหมายการรังวัดในประเทศไทย — only what the program could read from a source, each with its page.

Sources (the owner's own files):
* «เอกสารคำสอนวิชาการสำรวจ 1» ภาควิชาวิศวกรรมโยธา คณะวิศวกรรมศาสตร์ มหาวิทยาลัยสงขลานครินทร์ (LectureDoc.pdf):
  classes of traverse (PDF p. 72–74), levelling allowances (p. 85), taping practice (p. 52).
* «คู่มือการปฏิบัติงานเกี่ยวกับการรังวัดเพื่อออกหนังสือสำคัญสำหรับที่หลวง» กองฝึกอบรม กรมที่ดิน (dol10.pdf,
  394 scanned pages read page by page): the regulations listed in :data:`DOL_RULES` with their printed pages.
* The Department of Lands' page on the law of land surveying, given by the owner on 20 Dec (:data:`DOL_LAW_URL`).
"""
from __future__ import annotations

import math
import re

LECTURE = "เอกสารคำสอนวิชาการสำรวจ 1 ภาควิชาวิศวกรรมโยธา ม.สงขลานครินทร์"
DOL_BOOK = "คู่มือการปฏิบัติงานเกี่ยวกับการรังวัดเพื่อออกหนังสือสำคัญสำหรับที่หลวง (กองฝึกอบรม กรมที่ดิน)"
DOL_LAW_URL = "https://www.dol.go.th/map/page-1766047446/"

PEG_WORK = "ระเบียบสำนักเทคโนโลยีทำแผนที่ (กรมที่ดิน) ว่าด้วยการปฏิบัติงานรังวัดหมุดหลักฐานแผนที่ และปริมาณงานขั้นต่ำ พ.ศ. ๒๕๔๗"
# classes of a closed traverse: linear closure 1 : ratio, angular misclosure c″·√n (None: not given by the source)
TRAVERSE_CLASSES = {
    "1": {"name": "งานรังวัดชั้นหนึ่ง (ขั้นต่ำ 1:20,000)", "ratio": 20000, "angle_sec": None,
          "source": f"{LECTURE} หน้า 72 ข้อ 5.1"},
    "2": {"name": "งานรังวัดชั้นสอง (ขั้นต่ำ 1:10,000)", "ratio": 10000, "angle_sec": None,
          "source": f"{LECTURE} หน้า 72 ข้อ 5.1"},
    "3": {"name": "งานรังวัดชั้นสาม 1:5,000 · มุม 30″√n", "ratio": 5000, "angle_sec": 30.0,
          "source": f"{LECTURE} หน้า 72 ข้อ 5.1–5.2"},
    "4": {"name": "งานรังวัดชั้นสี่ 1:2,500 · มุม 1′√n", "ratio": 2500, "angle_sec": 60.0,
          "source": f"{LECTURE} หน้า 72 ข้อ 5.1 และตัวอย่างหน้า 74 (√5 ลิปดา = 134″ เมื่อ n = 5)"},
    "dol_main": {"name": "กรมที่ดิน เส้นโครงงานหมุดหลักฐานแผนที่หลัก 1:10,000 · มุม 10″√N", "ratio": 10000, "angle_sec": 10.0, "azimuth_pegs": 30,
                 "source": f"{PEG_WORK} หน้า ๖–๗ ข้อ ๔๖–๔๗"},
    "dol_minor": {"name": "กรมที่ดิน เส้นโครงงานหมุดหลักฐานแผนที่ย่อย 1:5,000 · มุม 30″√N", "ratio": 5000, "angle_sec": 30.0, "azimuth_pegs": 30,
                  "source": f"{PEG_WORK} หน้า ๖–๗ ข้อ ๔๖–๔๗"},
    "dol": {"name": "กรมที่ดิน เส้นโครงงานเก็บรายละเอียด 1:3,000 · มุม 45″√N", "ratio": 3000, "angle_sec": 45.0,
            "source": "ระเบียบกรมที่ดินว่าด้วยการรังวัดและทำแผนที่เพื่อเก็บรายละเอียดแปลงที่ดิน พ.ศ. ๒๕๔๒ หน้า ๓ ข้อ ๑๐–๑๑"},
    "0": {"name": "งานรังวัดทั่วไป 1:1,000", "ratio": 1000, "angle_sec": None,
          "source": f"{LECTURE} หน้า 72 ข้อ 5.1"},
}

# levelling: allowance C·√K mm, K the length of the run in km
LEVEL_CLASSES = {
    "1": {"name": "งานระดับชั้นหนึ่ง 4√K มม.", "c_mm": 4.0, "source": f"{LECTURE} หน้า 85 ข้อ 6"},
    "2": {"name": "งานระดับชั้นสอง 8√K มม.", "c_mm": 8.0, "source": f"{LECTURE} หน้า 85 ข้อ 6"},
    "3": {"name": "งานระดับชั้นสาม 12√K มม.", "c_mm": 12.0, "source": f"{LECTURE} หน้า 85 ข้อ 6"},
    "4": {"name": "งานระดับชั้นสี่ 25√K มม.", "c_mm": 25.0, "source": f"{LECTURE} หน้า 85 ข้อ 6"},
}

# the Royal Thai Survey Department's rule of 2539 as its school teaches it (the owner's course books, 23 Dec)
RTSD_TRAVERSE_BOOK = "วิชาการวงรอบ โรงเรียนแผนที่ กรมแผนที่ทหาร ภาคผนวก 1 หน้า 31–32"
RTSD_LEVEL_BOOK = "วิชาการระดับ โรงเรียนแผนที่ กรมแผนที่ทหาร หน้า 11 (ระเบียบว่าด้วยการสำรวจวางหมุดหลักฐานทางดิ่ง พ.ศ. 2539)"
RTSD_TRAVERSE = {
    "rtsd31": {"name": "กรมแผนที่ทหาร ชั้น 3 ประเภท 1 · 1:10,000 · มุม 15″√n", "ratio": 10000, "angle_sec": 15.0,
               "source": RTSD_TRAVERSE_BOOK},
    # the table prints 1/50,000, finer than its class 1; FGCC, which the book names as its basis, has 1:5,000 —
    # the owner (24 Dec «ใช้วงรอบ 1/5,000 ตาม FGCC») confirmed 1:5,000
    "rtsd32": {"name": "กรมแผนที่ทหาร ชั้น 3 ประเภท 2 · 1:5,000 · มุม 30″√n", "ratio": 5000, "angle_sec": 30.0,
               "source": f"{RTSD_TRAVERSE_BOOK} — ในตารางพิมพ์ 1/50,000 ซึ่งละเอียดกว่าประเภท 1 (1/10,000) "
                         "ใช้ 1/5,000 ตาม FGCC ที่เอกสารอ้างถึง (เจ้าของโปรแกรมยืนยัน 24 ธ.ค. 2569)"},
}
#: C of C √K mm for a section run both ways, and for the closure of the line or loop
RTSD_LEVEL = {
    "11": {"name": "ชั้นที่ 1 ประเภท 1", "section_mm": 3.0, "line_mm": 4.0, "source": RTSD_LEVEL_BOOK},
    "12": {"name": "ชั้นที่ 1 ประเภท 2", "section_mm": 4.0, "line_mm": 5.0, "source": RTSD_LEVEL_BOOK},
    "21": {"name": "ชั้นที่ 2 ประเภท 1", "section_mm": 6.0, "line_mm": 6.0, "source": RTSD_LEVEL_BOOK},
    "22": {"name": "ชั้นที่ 2 ประเภท 2", "section_mm": 8.0, "line_mm": 8.0, "source": RTSD_LEVEL_BOOK},
    "3": {"name": "ชั้นที่ 3", "section_mm": 12.0, "line_mm": 12.0, "source": RTSD_LEVEL_BOOK},
}

# taping practice for a required accuracy (ตารางที่ 4.1)
TAPING = {
    5000: ("ความยาวแถบวัดไม่เกิน ±0.2 ซม. ปรับแก้", "อุณหภูมิวัดละเอียด ±5 °C ปรับแก้", "ความลาดวัดละเอียด 2 % ปรับแก้",
           "การเล็งแนวปรับแก้ถ้าเกิน 30 ซม.", "แรงดึงไม่เกิน ±1 กก. ปรับแก้", "การจรดแถบวัดผิดไม่เกิน ±1 ซม."),
    2500: ("ความยาวแถบวัดไม่เกิน ±0.2 ซม. ปรับแก้", "อุณหภูมิปรับแก้ถ้าเกิน 30 °C", "ความลาดปรับแก้ถ้าเกิน 2 %",
           "การเล็งแนวปรับแก้ถ้าเกิน 30 ซม.", "แรงดึงใกล้เคียงแรงมาตรฐาน", "การจรดแถบวัดผิดไม่เกิน ±1 ซม."),
    1000: ("แถบวัดคุณภาพดี", "อุณหภูมิไม่ต้องวัด", "ความลาดปรับแก้ถ้าเกิน 5 %", "การเล็งแนวระมัดระวัง",
           "ให้แถบวัดตึง", "การจรดแถบวัดระมัดระวัง"),
}
TAPING_SOURCE = f"{LECTURE} หน้า 52 ตารางที่ 4.1"

# the Department of Lands' rules, as printed in the handbook (page = the handbook's printed page)
DOL_RULES = (
    ("ระเบียบสำนักนายกรัฐมนตรีว่าด้วยมาตรฐานระวางแผนที่และแผนที่รูปแปลงที่ดินในที่ดินของรัฐ พ.ศ. ๒๕๕๐",
     ("ข้อ ๑๑ ก่อนจัดทำระวางแผนที่ต้องรังวัดให้ได้พิกัดตำแหน่งของทุกมุมเขต ในระบบพิกัดฉากที่ปรับเข้ากับ"
      "ระบบพิกัดฉากที่ใช้ในราชการของกรมที่ดินได้",
      "ข้อ ๑๓ ระวางแผนที่เป็นระวางพื้นราบ กว้างยาวด้านละ ๕๐ ซม. มาตราส่วน ๑ : ๔,๐๐๐ แสดงลำดับชุดและหมายเลข"
      "ระวางแผนที่ภูมิประเทศ ๑ : ๕๐,๐๐๐ ของกรมแผนที่ทหาร",
      "ข้อ ๑๔ แผนที่รูปแปลงที่ดินแสดงค่าพิกัดฉากของระวางและพิกัดมุมเขตทุกมุม และจัดทำเป็นข้อมูลดิจิทัลด้วย",
      "ข้อ ๑๖ ส่งสำเนาแผนที่รูปแปลงและข้อมูลดิจิทัลให้กรมที่ดินภายใน ๖๐ วันนับแต่รังวัดเสร็จ"),
     "หน้า ๗๙–๘๒"),
    ("ระเบียบกรมที่ดินว่าด้วยการรังวัดสอบเขต แบ่งแยก และรวมโฉนดที่ดิน (ฉบับที่ ๒) พ.ศ. ๒๕๓๐ — ยกเลิกแล้วโดยฉบับ พ.ศ. ๒๕๖๖ (คงไว้อ่านงานเดิม)",
     ("ข้อ ๔ ในระวางระบบพิกัดฉาก ยู ที เอ็ม ใช้ระยะเป็นเมตร ทศนิยม ๓ ตำแหน่ง และค่าพิกัดฉากระบบ ยู ที เอ็ม",
      "ข้อ ๑๐ คำนวณพิกัดฉากของเส้นโครงงานหมุดหลักฐานแผนที่และโยงยึดหลักเขตในระบบ ยู ที เอ็ม โดยปรับแก้"
      "ระยะที่วัดได้จริงบนพื้นดินให้เป็นระยะบนแผนที่ (แบบ ร.ว.๒๕ ง)",
      "ข้อ ๑๓.๑ เนื้อที่ที่คำนวณในระบบพิกัดฉาก ยู ที เอ็ม ต้องแปลงเป็นเนื้อที่บนพื้นดินจริงก่อนนำไปใช้ (แบบ ร.ว.๒๕ จ)",
      "ข้อ ๑๘ การพิจารณาเกณฑ์เฉลี่ย ให้แปลงระยะที่วัดได้หรือระยะที่คำนวณได้เป็นระบบเดียวกันก่อนเปรียบเทียบ"),
     "หน้า ๗๐–๗๓"),
    ("ระเบียบกรมที่ดินว่าด้วยการออกหนังสือสำคัญสำหรับที่หลวง ข้อ ๖.๒–๖.๓",
     ("ที่ดินอยู่ห่างจากเส้นโครงงานหมุดหลักฐานแผนที่ของกรมที่ดินหรือกรมแผนที่ทหารไม่เกิน ๒ กม. ให้วางโครง"
      "หมุดหลักฐานแผนที่ออกจากหมุดดังกล่าว",
      "ห่างเกินกว่า ๒ กม. ให้วางโครงหมุดหลักฐานแผนที่บรรจบตัวเอง (รูปลอย) และยึดโยงถาวรวัตถุที่สังเกตได้ง่าย"),
     "หน้า ๓๐"),
    ("เกณฑ์เฉลี่ยการลงรูปแผนที่ในระวาง กรณีออกโฉนดที่ดินเฉพาะราย",
     ("ระยะในระวาง ๑.๐๐๐ เส้นลงมา คลาดเคลื่อนไม่เกิน ±๑ มม.",
      "๑.๐๐๐ ถึง ๕.๐๐๐ เส้น ไม่เกิน ±๒ มม.",
      "๕.๐๐๐ เส้นขึ้นไป ไม่เกิน ±๓ มม.",
      "ให้พิจารณาความยืดหดของระวางในช่องพิกัดที่ที่ดินบรรจุอยู่ประกอบด้วย"),
     "หน้า ๑๖๒"),
)

# satellite surveys, sheets and the One Map lines: other documents than the handbook, so each carries its own source
DOL_GNSS = (
    ("การรังวัดด้วยดาวเทียมและระวางแผนที่ของกรมที่ดิน",
     ("สถานีฐานเดี่ยว: แบบสถิต (Static) รับสัญญาณตั้งแต่ ๑ ชั่วโมง · แบบสถิตอย่างเร็ว (Rapid Static) ตั้งแต่ ๒๐ นาที",
      "ระยะบนแผนที่ = ระยะบนพื้นดิน × C × K โดย C = R / (R + H) และ K คือตัวคูณมาตราส่วนที่จุดใด ๆ",
      "ระวาง ๑ : ๔,๐๐๐ คลุม ๒,๕๐๐ ไร่ · ๑ : ๒,๐๐๐ คลุม ๖๒๕ ไร่ และแบ่งเป็น ๑ : ๕๐๐ ได้ ๑๖ ระวาง",
      "น.ส. ๓ ก. ที่รังวัดได้เนื้อที่เกินหลักฐานเดิมตั้งแต่ ๑๐ % ให้ปฏิบัติตามหนังสือ ที่ มท ๐๕๑๒.๕/ว ๓๖๗๗๒ ลงวันที่ ๒๘ ธ.ค. ๒๕๕๕"),
     "เอกสารถาม–ตอบ «๓. การคำนวณแผนที่» หน้า ๒๙–๓๙ ซึ่งอ้างระเบียบกรมที่ดิน พ.ศ. ๒๕๔๗, ๒๕๕๓ และ ๒๕๕๘ — ก่อนใช้งานราชการให้ตรวจกับระเบียบฉบับปัจจุบัน"),
    ("สีเส้นแนวเขตที่ดินของรัฐ ๑ : ๔,๐๐๐ (One Map)",
     ("ONE MAP แดง เส้น–จุด หนา ๓ มม. · หน่วยงานอื่นเส้นทึบ หนา ๒ มม.",
      "กรมป่าไม้ แดง · กรมพัฒนาที่ดิน เขียวเข้ม · ส.ป.ก. ส้ม · กรมอุทยานแห่งชาติฯ น้ำเงิน · กรมส่งเสริมสหกรณ์ ม่วง",
      "กรมธนารักษ์ ดำ · กรมทรัพยากรทางทะเลและชายฝั่ง ฟ้า · กรมที่ดิน ชมพู · กรมพัฒนาสังคมและสวัสดิการ น้ำตาล",
      "เขตตำบล อำเภอ จังหวัด: ดำ เส้นประ หนา ๑ มม."),
     "คู่มือการใช้งาน GIS สำหรับการบริหารจัดการที่ดิน กรมที่ดิน พ.ศ. ๒๕๖๔ ภาคผนวก"),
)

# the handbook's plotting tolerance, in the units it prints: (upper length in เส้น, ± mm on the sheet)
PLOT_TOLERANCE = ((1.0, 1.0), (5.0, 2.0), (math.inf, 3.0))
SEN_M = 40.0                       # 1 เส้น = 20 วา = 40 ม.
WA_M = 2.0                         # 1 วา = 2 ม.


def plot_tolerance_mm(length_sen: float) -> float:
    """The handbook's (p. 162) allowance on the sheet for a line of ``length_sen`` เส้น."""
    for top, mm in PLOT_TOLERANCE:
        if length_sen <= top:
            return mm
    return PLOT_TOLERANCE[-1][1]


def sheet_mm_to_ground_m(mm: float, scale: float = 4000.0) -> float:
    """A length on a sheet of 1 : ``scale`` in metres on the ground (1 mm at 1:4,000 = 4 m)."""
    return mm * scale / 1000.0


def angle_allowance_sec(cls: dict, n: int):
    c = cls.get("angle_sec")
    return None if c is None else c * math.sqrt(max(n, 1))


def check_traverse(result: dict, n_angles: int, cls: dict) -> dict:
    """Judge a :func:`core.wanic_survey.traverse` result against one class of :data:`TRAVERSE_CLASSES`."""
    notes = []
    ok = True
    allow = angle_allowance_sec(cls, n_angles)
    mis = abs(result["angular_misclosure_sec"])
    if allow is not None:
        good = mis <= allow + 1e-6
        ok &= good
        notes.append(f"  มุม: {mis:.1f}″ เทียบกับ {cls['angle_sec']:g}″√{n_angles} = {allow:.1f}″ → "
                     + ("ผ่าน" if good else "ไม่ผ่าน"))
    else:
        notes.append("  มุม: แหล่งที่มาไม่ได้กำหนดเกณฑ์มุมของชั้นนี้")
    good = result["ratio"] >= cls["ratio"]
    ok &= good
    r = result["ratio"]
    notes.append(f"  ระยะ: 1 : {r:,.0f} เทียบกับ 1 : {cls['ratio']:,} → " + ("ผ่าน" if good else "ไม่ผ่าน")
                 if math.isfinite(r) else f"  ระยะ: ปิดสนิท เทียบกับ 1 : {cls['ratio']:,} → ผ่าน")
    if n_angles > cls.get("azimuth_pegs", math.inf):
        notes.append(f"  ⚠ มี {n_angles} หมุด เกิน {cls['azimuth_pegs']}: ต้องรังวัดภาคของทิศทุกประมาณ 20 หมุด ให้แต่ละช่วงไม่เกิน 25 หมุด (ข้อ ๘)")
    return {"passes": bool(ok), "angle_allowance_sec": allow, "notes": notes}


def html() -> str:
    """The standards-and-law page of the survey panel."""
    out = ["<h3>มาตรฐานและกฎหมายการรังวัดในประเทศไทย</h3>",
           f"<p>กฎหมายการรังวัดที่ดินของกรมที่ดิน: <a href='{DOL_LAW_URL}'>{DOL_LAW_URL}</a></p>",
           "<h4>ชั้นงานวงรอบ</h4><table border='1' cellpadding='3' cellspacing='0'>"
           "<tr><th>ชั้นงาน</th><th>ระยะ</th><th>มุม</th></tr>"]
    for c in TRAVERSE_CLASSES.values():
        a = "—" if c["angle_sec"] is None else ("1′√n" if c["angle_sec"] == 60 else f"{c['angle_sec']:g}″√n")
        out.append(f"<tr><td>{re.split(r" [(]| 1:", c['name'])[0]}</td><td>1 : {c['ratio']:,}</td><td>{a}</td></tr>")
    out.append(f"</table><p><i>ที่มา: {LECTURE} หน้า 72–74 · ชั้นงานของกรมที่ดิน: {PEG_WORK} และระเบียบเก็บรายละเอียดแปลงที่ดิน พ.ศ. ๒๕๔๒</i></p>")
    out.append("<h4>งานระดับ (K = ระยะทางเป็นกิโลเมตร)</h4><ul>")
    out += [f"<li>{c['name']}</li>" for c in LEVEL_CLASSES.values()]
    out.append(f"</ul><p><i>ที่มา: {LECTURE} หน้า 85</i></p>")
    out.append("<h4>เกณฑ์กรมแผนที่ทหาร</h4><ul>")
    out += [f"<li>{c['name']}<br><i>ที่มา: {c['source']}</i></li>" for c in RTSD_TRAVERSE.values()]
    out += [f"<li>งานระดับ{c['name']}: ไป–กลับ {c['section_mm']:g}√K มม. · บรรจบ {c['line_mm']:g}√K มม.</li>"
            for c in RTSD_LEVEL.values()]
    out.append(f"</ul><p><i>ที่มางานระดับ: {RTSD_LEVEL_BOOK}</i></p>")
    out.append("<h4>ข้อปฏิบัติการวัดระยะด้วยแถบวัด</h4>")
    for k, rows in TAPING.items():
        out.append(f"<p><b>1 : {k:,}</b> — " + " · ".join(rows) + "</p>")
    out.append(f"<p><i>ที่มา: {TAPING_SOURCE}</i></p>")
    out.append(f"<h4>ระเบียบที่เกี่ยวข้อง</h4><p><i>จาก {DOL_BOOK}</i></p>")
    for title, items, page in DOL_RULES:
        out.append(f"<p><b>{title}</b> ({page})</p><ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
    from core.wanic_landsurvey import RULES
    from core.wanic_satpeg import RULES as PEG_RULES
    out.append(f"<h4>ระเบียบกรมที่ดินที่ใช้ในแท็บ «รังวัดที่ดิน» และ «หมุดดาวเทียม»</h4><p><i>อ่านจากเว็บกรมที่ดิน <a href='{DOL_LAW_URL}'>{DOL_LAW_URL}</a> "
               "เมื่อ 24 ธ.ค. 2569 ตรวจซ้ำ 2 ม.ค. 2570 — ก่อนใช้งานราชการให้ตรวจว่ามีฉบับแก้ไขใหม่กว่าหรือไม่</i></p>")
    for title, items, page in RULES + PEG_RULES:
        out.append(f"<p><b>{title}</b> ({page})</p><ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
    from core.wanic_landsurvey import DOL_CATALOG, DOL_CATALOG_NOTE, DOL_MAP_PAGE
    out.append(f"<h4>กฎหมายและระเบียบการรังวัดของกรมที่ดินทั้งหมด (สถานะ)</h4><p><i>{DOL_CATALOG_NOTE} · "
               f"<a href='{DOL_MAP_PAGE}'>{DOL_MAP_PAGE}</a></i></p><table border='1' cellspacing='0' cellpadding='3'>"
               "<tr><th>ประเภท</th><th>เรื่อง</th><th>สถานะ</th><th>ที่โปรแกรมใช้ / หมายเหตุ</th></tr>")
    for kind, title, st, note, url in DOL_CATALOG:
        col = "#B00020" if st.startswith("ยกเลิก") else "#1E6B3A"
        out.append(f"<tr><td>{kind}</td><td><a href='{url}'>{title}</a></td><td><font color='{col}'>{st}</font></td>"
                   f"<td>{note}</td></tr>")
    out.append("</table>")
    out.append("<h4>งานดาวเทียม ระวาง และแนวเขตที่ดินของรัฐ</h4>")
    for title, items, source in DOL_GNSS:
        out.append(f"<p><b>{title}</b></p><ul>" + "".join(f"<li>{i}</li>" for i in items) + f"</ul><p><i>ที่มา: {source}</i></p>")
    out.append("<h4>หน่วยที่ดิน</h4><p>1 ไร่ = 4 งาน = 400 ตารางวา = 1,600 ตร.ม. · 1 วา = 2 ม. · "
               "1 เส้น = 20 วา = 40 ม.</p>")
    out.append("<h4>พื้นหลักฐานและเส้นโครงแผนที่</h4><p>WGS84 (EPSG:4326) UTM โซน 47N/48N (EPSG:32647/32648) · "
               "Indian 1975 (EPSG:4240) UTM โซน 47N/48N (EPSG:24047/24048) · ค่าแปลงพื้นหลักฐาน "
               "ของกรมแผนที่ทหาร ΔX 204.4798 ΔY 837.8940 ΔZ 294.7765 ม. (ค่าเริ่มต้น) · EPSG:1304 (±5 ม.) สำหรับงานเดิม"
               "ที่ทำด้วยชุดของสหรัฐฯ</p><p>ความสูง: H (รทก.) = h (เหนือทรงรี WGS84) − N (ความสูงจีออยด์ TGM2017) · "
               "TGM2017 ถูกต้องราว 5–10 ซม. ในที่ราบ และราว 20 ซม. ในภูเขา <i>(เอกสารวิชา 01218411 "
               "การสำรวจจีออเดซึก)</i></p>")
    return "\n".join(out)
