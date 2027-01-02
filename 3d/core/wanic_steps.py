# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ลำดับขั้นการทำงานบนปุ่ม (owner 2 Jan «ให้เพิ่มปุ่มการทำงานทุกปุ่ม รัน 1 2 3 ทุกงาน ว่าเริ่มงานจากจุดไหน
เพื่อให้ผู้ใช้เข้าใจง่าย และทำงานได้ง่ายขึ้น»).

Every working panel gets its step numbers: each button is prefixed with its step («1.», «2.3»), its tooltip says
which step it is, and a line at the top of the panel (or of each survey tab) says where to start and the order.

:data:`PLANS` holds, per panel, sections ``(tab, banner, [(label, words in the button's text), …])``: ``tab`` the
survey tab's name (``None`` = the whole panel); the buttons of a section are matched in the order they stand on the
screen, each entry taking the first button not yet numbered whose text holds its words. A section with no plan is
numbered 1, 2, 3 … in screen order (:func:`number_in_order`), so a new tab or button is never left without a step.
"""
from __future__ import annotations

import re

#: the numbers this module puts in front of a button's text (kept off when numbering again)
_NUM = re.compile(r"^(?:[ก-ฮ]?\d+(?:\.\d+)*\.?|[ก-ฮ]\d*(?:\.\d+)*)\s+")

_P = "parcel"

PLANS = {
    "survey": [
        ("เอกสารที่ดิน → หมุด",
         "เริ่มที่ <b>1</b> นำเข้าหมุด (เลือกวิธีเดียว) → <b>2</b> ตรวจหมุด → <b>3</b> คำนวณเนื้อที่ → "
         "<b>4</b> หาตำแหน่งแปลง → <b>5</b> สร้างในโมเดล → <b>6</b> ผังเมือง หมุดหลักฐาน → <b>7</b> ถนน → "
         "<b>8</b> ระดับดิน ถมดิน → <b>9</b> แบ่งแปลง หลายแปลง → <b>10</b> ส่งออกรายงาน",
         [("1.1", "แนบเอกสารที่ดิน"), ("1.2", "ข้อมูลแปลงจาก LandsMaps"), ("1.3", "นำเข้า CSV"),
          ("1.4", "คลิกหมุดบนรูปเอกสาร"),
          ("2.1", "ใช้ทุกหมุด"), ("2.2", "ไม่ใช้ทุกหมุด"), ("2.3", "เลือกอัตโนมัติ"), ("2.4", "เรียงหมุดรอบแปลง"),
          ("2.5", "▲"), ("2.6", "▼"),
          ("3", "คำนวณเนื้อที่"),
          ("4.1", "หาตำแหน่งที่ดินและสร้างแปลง"), ("4.2", "แผนที่แปลง"), ("4.3", "Google Earth"),
          ("4.4", "Google Maps"),
          ("5.1", "สร้างหมุดและผิวที่ดิน"), ("5.2", "ภาพจริงรอบแปลง"),
          ("6.1", "ผังเมืองและข้อกำหนดที่ดิน"), ("6.2", "สีผังเมืองบนแปลง"), ("6.3", "หมุดหลักฐานจังหวัด"),
          ("7.1", "สร้างถนนตามแผนที่"), ("7.2", "สร้างถนนตามด้านที่ติดถนน"), ("7.3", "สร้างถนนจากเส้นที่เลือก"),
          ("7.4", "สร้างทางรอง"), ("7.5", "ชื่อซอย"),
          ("8.1", "สร้างจุดระดับ"), ("8.2", "ส่งออกจุดระดับ"), ("8.3", "วิเคราะห์ความสูงถมดิน"),
          ("9.1", "แบ่งแปลง"), ("9.2", "เพิ่มแถวแปลง"), ("9.3", "สร้างทุกแปลงในโมเดล"),
          ("9.4", "ส่งออกรายงานแยกแปลง"),
          ("10.1", "รายงานแปลงที่ดิน"), ("10.2", "รายงานถนน"), ("10.3", "รายงานรวมแปลงและถนน")]),
        ("ทิศ มุม ปรับแก้ รายงาน",
         "กรอกหมุดในตาราง (หรือเปิดจากแท็บ «เอกสารที่ดิน → หมุด») แล้ว <b>1</b> คำนวณ → <b>2</b> ใช้พิกัดที่ปรับแก้ → "
         "<b>3</b> รายงาน PDF → <b>4</b> ดูบนแผนที่",
         [("1", "คำนวณ ทิศ มุม"), ("2", "ใช้พิกัดที่ปรับแก้"), ("3", "รายงาน PDF"), ("4.1", "Google Earth"),
          ("4.2", "Google Maps")]),
        ("สมุดสนาม",
         "<b>1</b> เริ่มวงรอบใหม่ → กรอกค่าที่อ่านได้ในสนาม → <b>2</b> คำนวณสมุดสนาม → <b>3</b> ส่งเข้าแท็บวงรอบ",
         [("1", "เริ่มวงรอบใหม่"), ("2", "คำนวณสมุดสนาม"), ("3", "ส่งเข้าแท็บวงรอบ")]),
        ("สมุดระดับ",
         "<b>1</b> เพิ่มแถวและกรอกค่าอ่านไม้ → <b>2</b> คำนวณ → <b>3</b> ล้างตารางเมื่อเริ่มงานใหม่",
         [("1", "เพิ่มแถว"), ("2", "คำนวณสมุดระดับ"), ("3", "ล้างตาราง")]),
        ("สายระดับ ไป–กลับ",
         "กรอกค่าแต่ละช่วง → <b>1</b> คำนวณและเพิ่มลงตาราง (ทำซ้ำทุกช่วง) → <b>2</b> คำนวณและปรับแก้ทั้งสาย",
         [("1", "คำนวณตอนนี้และเพิ่มลงตาราง"), ("2", "คำนวณและปรับแก้สายระดับ")]),
        ("ความสูง GNSS → รทก.",
         "<b>1</b> บันทึก INPUT.DAT → ประมวลผลด้วยโปรแกรมแบบจำลองยีออยด์ → <b>2</b> อ่าน OUTPUT.DAT → "
         "<b>3</b> คำนวณค่าระดับ รทก.",
         [("1", "บันทึก INPUT.DAT"), ("2", "อ่าน OUTPUT.DAT"), ("3", "คำนวณค่าระดับ")]),
        ("จุดสำรวจ → รทก.",
         "วางจุดสำรวจในช่อง → <b>1</b> ถ่ายระดับเข้า รทก. → <b>2</b> บันทึก CSV → <b>3</b> บันทึก DXF",
         [("1", "ถ่ายระดับเข้า"), ("2", "บันทึก CSV"), ("3", "บันทึก DXF")]),
        ("วางโค้งราบ", "กรอกมุม รัศมี สถานี PI → <b>1</b> คำนวณตารางวางโค้ง → <b>2</b> บันทึก CSV",
         [("1", "คำนวณตารางวางโค้ง"), ("2", "บันทึก CSV")]),
        ("โค้งดิ่ง / ยกโค้ง",
         "โค้งดิ่ง: <b>1.1</b> คำนวณ → <b>1.2</b> บันทึก · การยกโค้ง: <b>2.1</b> คำนวณ → <b>2.2</b> บันทึก "
         "(ทำแยกกันได้)",
         [("1.1", "คำนวณโค้งดิ่ง"), ("1.2", "บันทึก CSV"), ("2.1", "คำนวณการยกโค้ง"), ("2.2", "บันทึก CSV")]),
        ("วางผัง / ปริมาตรดิน",
         "แต่ละหัวข้อทำแยกกัน: <b>1</b> วางผังมุมและระยะ · <b>2</b> ค่าอ่านไม้ F.S. · <b>3</b> ปริมาตรดิน · "
         "<b>4</b> ปริมาตร · <b>5</b> ระดับสอบกลับ",
         [("1.1", "คำนวณมุมและระยะวางผัง"), ("1.2", "บันทึก CSV"), ("2", "หาค่าอ่านไม้"),
          ("3", "คำนวณปริมาตรดิน"), ("4", "คำนวณปริมาตร"), ("5", "คำนวณระดับสอบกลับ")]),
        ("ข่ายงาน CPM", "กรอกกิจกรรม → <b>1</b> คำนวณข่ายงาน → <b>2</b> บันทึก CSV",
         [("1", "คำนวณข่ายงาน"), ("2", "บันทึก CSV")]),
        ("ปรับแก้ลีสท์สแควร์",
         "โครงข่าย: <b>1.1</b> ปรับแก้ → <b>1.2</b> บันทึก · ค่าวัดซ้ำ: <b>2</b> หาค่าเฉลี่ยและความเชื่อมั่น",
         [("1.1", "ปรับแก้โครงข่าย"), ("1.2", "บันทึก CSV"), ("2", "หาค่าเฉลี่ย")]),
        ("โครงข่ายพิกัดราบ", "กรอกหมุดและค่าวัด → <b>1</b> ปรับแก้ → <b>2</b> บันทึก CSV",
         [("1", "ปรับแก้โครงข่ายราบ"), ("2", "บันทึก CSV")]),
        ("โดรน / ภาพถ่าย",
         "<b>1</b> หาความสูงบินจากความถูกต้องที่ต้องการ → <b>2</b> คำนวณแผนการบิน → <b>3</b> คำนวณความถูกต้อง",
         [("1", "หาความสูงบิน"), ("2", "คำนวณแผนการบิน"), ("3", "คำนวณความถูกต้อง")]),
        ("รังวัดที่ดิน (กรมที่ดิน)",
         "กรอกหมุดและค่ารังวัด → <b>1</b> คำนวณและตรวจ → <b>2</b> บันทึกรายการคำนวณ → <b>3</b> ล้างตารางเมื่อเริ่มงานใหม่",
         [("1", "คำนวณและตรวจ"), ("2", "บันทึกรายการคำนวณ"), ("3", "ล้างตาราง")]),
        ("หมุดดาวเทียม (กรมที่ดิน)",
         "กรอกค่ารับสัญญาณแต่ละครั้ง → <b>1</b> คำนวณและตรวจ → <b>2</b> บันทึกรายการคำนวณ → <b>3</b> ล้างตาราง",
         [("1", "คำนวณและตรวจ"), ("2", "บันทึกรายการคำนวณ"), ("3", "ล้างตาราง")]),
        ("รายงานแปลงที่ดิน",
         "<b>1</b> เปิดงานหรือใส่แปลงตัวอย่าง → <b>2</b> หมุดเขต → <b>3</b> จุดระดับในแปลง → <b>4</b> ข้อมูลในรายงาน → "
         "<b>5</b> คำนวณ → <b>6</b> บันทึกรายงาน PDF → <b>7</b> บันทึกงาน",
         [("1.1", "เปิดงาน"), ("1.2", "ใส่แปลงตัวอย่าง"), ("2.1", "เปิดแนวเขตจากไฟล์"), ("2.2", "เพิ่มแถว"),
          ("2.3", "ใช้หมุดจากแท็บ"), ("3.1", "เปิดไฟล์จุดสำรวจ"), ("3.2", "ใช้จุดจากแท็บ"), ("4", "เลือกภาพถ่าย"),
          ("5", "คำนวณ"), ("6", "บันทึกรายงาน PDF"), ("7", "บันทึกงาน")]),
    ],
    "building": [
        (None,
         "มี 2 ทางเริ่มงาน — <b>ทาง ก.</b> สร้างจากแบบตัวอย่าง: เลื่อนลงไปกรอบ 🏡 ทำตามปุ่ม <b>ก1 → ก3</b> · "
         "<b>ทาง ข.</b> ออกแบบเอง: <b>1</b> เริ่มผัง → <b>2</b> ชั้น → <b>3</b> วางห้อง → <b>4</b> เครื่องมือผัง → "
         "<b>5</b> ฝ้า บัว → <b>6</b> คลังชิ้นส่วน → <b>7</b> หลังคา → <b>8</b> สร้างโมเดล → <b>9</b> เพิ่มชิ้นส่วน → "
         "<b>10</b> ตรวจโครงสร้าง → <b>11</b> BOQ และส่งออกแบบ → <b>12</b> แผนงาน 4D 5D",
         [("ก1", "เลือกจากรูป"), ("ก1", "เลือกจากรูป"),
          ("ก3.1", "ด้านหน้า"), ("ก3.2", "ด้านขวา"), ("ก3.3", "ด้านหลัง"), ("ก3.4", "ด้านซ้าย"),
          ("ก3.5", "รูปตัด ก-ก"), ("ก3.6", "รูปตัด ข-ข"), ("ก3.7", "แผ่นแบบ 4 ด้าน"), ("ก3.8", "สร้างบ้านทันที"),
          ("1.1", "สร้างผังจากกริด"), ("1.2", "นำเข้าแบบแปลน PDF"),
          ("2.1", "ชั้นใหม่"), ("2.2", "คัดลอกชั้นนี้ขึ้นไป"), ("2.3", "ลบชั้น"), ("2.4", "บันไดอัตโนมัติ"),
          ("3.1", "วิธีใช้ผัง"), ("3.2", "ห้องนอน"), ("3.3", "ห้องนอนใหญ่"), ("3.4", "ห้องน้ำ"),
          ("3.5", "ห้องนั่งเล่น"), ("3.6", "ห้องรับประทานอาหาร"), ("3.7", "ห้องครัว"), ("3.8", "ห้องทำงาน"),
          ("3.9", "ห้องพระ"), ("3.10", "ห้องเก็บของ"), ("3.11", "ห้องซักล้าง"), ("3.12", "โถงทางเดิน"),
          ("3.13", "บันได"), ("3.14", "ระเบียง"), ("3.15", "ที่จอดรถ"), ("3.16", "ห้องอาบน้ำ"),
          ("3.17", "หมุน 90°"),
          ("4.1", "พอดีหน้าจอ"), ("4.2", "ย้อน"), ("4.3", "ทำซ้ำ"), ("4.4", "ล้างห้องชั้นนี้"),
          ("4.5", "เส้นคานอิสระ"), ("4.6", "ตรวจประตู/หน้าต่างซ้อนกัน"), ("4.7", "ชุดห้องน้ำ/ห้องนอน/ครัว"),
          ("4.8", "จัดห้องน้ำใหม่"), ("4.9", "ภาพ 3 มิติห้องน้ำ"),
          ("5.1", "บัวเชิงผนัง"), ("5.2", "บัวฝ้า"),
          ("6.1", "เบอร์ใหม่"), ("6.2", "บันทึกเบอร์นี้"),
          ("7.1", "โครงเหล็กรูปพรรณ"), ("7.2", "โครงไม้"), ("7.3", "วางชุดนี้"), ("7.4", "โดมคลุมสนามกีฬา"),
          ("7.5", "ค่ายมวย"),
          ("8.1", "สร้าง/อัปเดตโมเดล"), ("8.2", "อัปเดตเฉพาะส่วนที่เปลี่ยน"), ("8.3", "คำนวณโครงสร้างใหม่ทุกรายการ"),
          ("9.1", "➕ ผนัง"), ("9.2", "➕ คาน"), ("9.3", "➕ เสา"), ("9.4", "➕ หลังคา"), ("9.5", "➕ ฐานราก"),
          ("10.1", "แสดงเฉพาะโครงสร้าง"), ("10.2", "แสดงเหล็กเสริม"), ("10.3", "3D"), ("10.4", "2D (บน)"),
          ("10.5", "รูปด้านหน้า"), ("10.6", "รูปด้านหลัง"), ("10.7", "รูปด้านซ้าย"), ("10.8", "รูปด้านขวา"),
          ("10.9", "แสดงไม้แบบ"), ("10.10", "ระบายสีตามอัตราส่วน"), ("10.11", "สรุปโครงสร้าง"),
          ("10.12", "แผนภาพบนโมเดล"), ("10.13", "แสดงทั้งหมด"), ("10.14", "เปิด-ปิดโครงสร้างทีละรายการ"),
          ("10.15", "ผลคำนวณชิ้นที่เลือก"),
          ("11.1", "BOQ ตามหลักเกณฑ์"), ("11.2", "ส่งออกแบบ"), ("11.3", "แบ็กอัพชีต"),
          ("12.1", "แสดงอาคาร 4D"), ("12.2", "ก่อสร้างทีละขั้น"), ("12.3", "แสดงอาคาร 5D"),
          ("13", "ลบสิ่งที่สร้างโดย")]),
    ],
    "road": [
        (None,
         "เริ่มที่ <b>1</b> ข้อมูลสำรวจและแนวทาง → <b>2</b> รูปแบบทาง → <b>3</b> โครงสร้างชั้นทาง → <b>4</b> เส้นระดับ PVI → "
         "<b>5</b> ตำแหน่งบนแผนที่ → <b>6</b> วิเคราะห์ → <b>7</b> สร้างโมเดล 3 มิติ → <b>8</b> รายงานและส่งออก → "
         "<b>9</b> ตรวจพื้นที่ก่อสร้าง",
         [("1.1", "นำเข้าจุดสำรวจ"), ("1.2", "แนวทางจากจุด CL"), ("1.3", "แนวทางจากหมุด PI"), ("1.4", "ใช้เส้นที่เลือก"),
          ("1.5", "ปรับค่ากึ่งกลาง"), ("1.6", "กลับทิศ"), ("1.7", "คืนค่า CL เดิม"),
          ("3.1", "ออกแบบความหนาโครงสร้างทาง"), ("3.2", "ตรวจเสถียรภาพลาดคันทาง"),
          ("4.1", "➕ เพิ่ม"), ("4.2", "➖ ลบ"), ("4.3", "PVI อัตโนมัติ"),
          ("5.1", "จังหวัด อำเภอ ตำบล"), ("5.2", "เปิดใน Google Earth"), ("5.3", "Google Earth บนเว็บ"),
          ("6", "วิเคราะห์"),
          ("7.1", "สร้างโมเดล 3 มิติ"), ("7.2", "ถนนที่สร้างเสร็จ 3 มิติ"),
          ("8.1", "รายงาน + ปริมาณงาน"), ("8.2", "CSV ปริมาณดิน"), ("8.3", "Excel ปริมาณดิน"), ("8.4", "💾 DXF"),
          ("8.5", "แบบงานทาง A3"),
          ("9", "ตรวจสอบพื้นที่ก่อสร้าง")]),
    ],
    "rc": [
        (None,
         "ทำตามรายการซ้ายมือ <b>1</b> กริด → <b>2</b> ฐานราก → <b>3</b> ตอม่อ → <b>4</b> คานคอดิน → <b>5</b> พื้น → "
         "<b>6</b> เสา + คาน → <b>7</b> หลังคา → <b>8</b> เหล็กเสริม BOQ → <b>9</b> คำนวณ · ปุ่มของแต่ละขั้นมีเลขขั้นนำหน้า",
         [("1.1", "โหมดกริด"), ("1.2", "ค่าที่ใช้ออกแบบ"),
          ("2.1", "เสาเข็ม 2 ขนาด"),
          ("5.1", "Flat Slab"), ("5.2", "พื้นยื่น"),
          ("6.1", "น้ำหนักเพิ่มบนคาน"), ("6.2", "คานยื่น"), ("6.3", "บันได คสล."), ("6.4", "ชิ้นส่วนเขียนอิสระ"),
          ("7.1", "ปั้นหยา"), ("7.2", "จั่ว"), ("7.3", "จั่วซ้อน"), ("7.4", "มะนิลา"), ("7.5", "เพิงหมาแหงน"),
          ("7.6", "ทรงไทย"), ("7.7", "นอร์ดิก"), ("7.8", "มินิมอล ชุดที่ 1"), ("7.9", "มินิมอล ชุดที่ 2"),
          ("7.10", "มินิมอล ชุดที่ 3"), ("7.11", "มินิมอล ชุดที่ 4"), ("7.12", "โครงเหล็ก"), ("7.13", "โครงไม้"),
          ("7.14", "ออกแบบ Truss"), ("7.15", "ออกแบบเหล็กรูปพรรณ"), ("7.16", "แป / Sag Rod"),
          ("9.1", "สร้าง/อัปเดตโมเดล"), ("9.2", "Checkload"), ("9.3", "แรงด้านข้าง"), ("9.4", "เครื่องมือแผ่นดินไหว"),
          ("9.5", "แสดงเฉพาะชิ้นที่ไม่ผ่าน"), ("9.6", "เลือกชิ้นส่วนในโมเดล"), ("9.7", "แก้ไขให้ผ่าน"),
          ("9.8", "แก้ชิ้นที่เลือกให้ผ่าน"), ("9.9", "พิมพ์รายการคำนวณ")]),
    ],
    "selfbuild": [
        (None,
         "เริ่มที่ <b>1</b> เลือกชิ้นส่วนและจุดวาง → <b>2</b> สร้าง (ทำซ้ำตั้งแต่เสาเข็มถึงหลังคา) → "
         "<b>3</b> คำนวณโครงสร้าง → <b>4</b> ส่งออก BOQ",
         [("1", "ใช้จุดที่เลือกในโมเดล"), ("2", "🧱 สร้าง"), ("3", "คำนวณโครงสร้าง"), ("4", "ส่งออก BOQ")]),
    ],
}


def bare(text: str) -> str:
    """The button's text without a step number put on it before."""
    return _NUM.sub("", text or "", count=1)


def number(button, label: str) -> None:
    """Put step ``label`` in front of the button's text, and in its tooltip."""
    t = bare(button.text())
    button.setText(f"{label}. {t}" if re.fullmatch(r"[ก-ฮ]?\d+", label) else f"{label} {t}")
    tip = button.toolTip() or ""
    tip = re.sub(r"^ขั้นที่ \S+\n?", "", tip)
    button.setToolTip(f"ขั้นที่ {label}" + (f"\n{tip}" if tip else ""))
    button.setProperty("wanic_step", label)


def _buttons(w):
    """The push buttons under ``w`` with text, in their order on the screen (top to bottom, left to right)."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QPushButton
    out = []
    for i, b in enumerate(w.findChildren(QPushButton)):
        if not (b.text() or "").strip():
            continue
        p = b.mapTo(w, QPoint(0, 0))
        out.append(((p.y(), p.x(), i), b))
    return [b for _k, b in sorted(out, key=lambda kb: kb[0])]


def _core(text: str) -> str:
    """The words of a button: no step number, no leading symbol or emoji, no trailing «…»."""
    return re.sub(r"^\W+", "", bare(text)).rstrip("….").strip()


def number_by_plan(w, entries) -> list:
    """Number the buttons under ``w`` by ``entries`` [(label, words)]: a button whose words are exactly these first,
    then one that holds them; returns the entries no button matched."""
    todo = _buttons(w)
    got = {}
    for exact in (True, False):
        for i, (label, words) in enumerate(entries):
            if i in got:
                continue
            k = _core(words)
            hit = next((b for b in todo if (_core(b.text()) == k if exact else k in _core(b.text()))), None)
            if hit is not None:
                todo.remove(hit)
                got[i] = hit
    missing = []
    for i, (label, words) in enumerate(entries):
        if i in got:
            number(got[i], label)
        else:
            missing.append((label, words))
    rest = [b for b in todo if not b.property("wanic_step")]
    last = max((int(re.match(r"[ก-ฮ]?(\d+)", e[0]).group(1)) for e in entries if re.match(r"[ก-ฮ]?\d", e[0])),
               default=0)
    for k, b in enumerate(rest, 1):                      # a button added later: after the last step, never unnumbered
        number(b, f"{last + 1}.{k}" if len(rest) > 1 else str(last + 1))
    return missing


def number_in_order(w, bs=None) -> str:
    """A tab with no plan: 1, 2, 3 … in screen order; returns the banner for it."""
    bs = _buttons(w) if bs is None else bs
    for k, b in enumerate(bs, 1):
        number(b, str(k))
    if not bs:
        return ""
    if len(bs) == 1:
        return f"กรอกข้อมูล แล้วกด <b>1</b> {bare(bs[0].text())}"
    return "กรอกข้อมูล แล้วทำตามปุ่ม " + " → ".join(f"<b>{k}</b>" for k in range(1, len(bs) + 1))


def banner(html: str):
    from PySide6.QtWidgets import QLabel
    lab = QLabel("🧭 <b>ลำดับการทำงาน:</b> " + html)
    lab.setWordWrap(True)
    lab.setObjectName("wanic_steps_banner")
    lab.setStyleSheet("QLabel#wanic_steps_banner { background: #FFF6D9; border: 1px solid #E0B84C; "
                      "border-radius: 4px; padding: 4px 6px; color: #3A2C00; }")
    return lab


def _put_on_top(container, lab) -> None:
    """The banner above everything in ``container`` (a scroll area's page is wrapped so any layout takes it)."""
    from PySide6.QtWidgets import QBoxLayout, QScrollArea, QVBoxLayout, QWidget
    if isinstance(container, QScrollArea):
        inner = container.takeWidget()
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(lab)
        v.addWidget(inner, 1)
        container.setWidget(box)
        return
    lay = container.layout()
    if isinstance(lay, QBoxLayout) and lay.direction() in (QBoxLayout.LeftToRight, QBoxLayout.RightToLeft):
        for i in range(lay.count()):                    # a list beside the page (the RC steps): on top of the page
            sub = lay.itemAt(i).layout()
            if isinstance(sub, QBoxLayout):
                sub.insertWidget(0, lab)
                return
    if isinstance(lay, QBoxLayout):
        lay.insertWidget(0, lab)


def apply(panel, key: str) -> list:
    """Number every button of ``panel`` (PLANS[key]) and put the order on top; returns what no button matched."""
    from PySide6.QtWidgets import QTabWidget
    install()                                            # the windows these panels open get their numbers too
    missing = []
    secs = PLANS.get(key, [])
    tabs = getattr(panel, "tabs", None) if key == "survey" else None
    if isinstance(tabs, QTabWidget):
        plans = {t: (b, e) for t, b, e in secs}
        orders = {}
        for i in range(tabs.count()):
            page = tabs.widget(i)
            name = tabs.tabText(i)
            if name in plans:
                html, entries = plans[name]
                missing += [(name,) + m for m in number_by_plan(page, entries)]
            else:
                html = number_in_order(page)
            orders[i] = html
        # one line above the tabs, saying the order of the tab that is open (wraps to the panel's width)
        lab = banner("")
        panel.steps_banner, panel.steps_orders = lab, orders

        def show(i, _l=lab, _o=orders, _t=tabs):
            html = _o.get(i) or ""
            _l.setText(f"🧭 <b>ลำดับการทำงาน «{_t.tabText(i)}»:</b> " + html if html else "")
            _l.setVisible(bool(html))
        tabs.currentChanged.connect(show)
        lay = panel.layout()
        k = lay.indexOf(tabs) if lay is not None else -1
        if k >= 0:
            lay.insertWidget(k, lab)
        show(tabs.currentIndex())
        return missing
    for _t, html, entries in secs:
        missing += [(key,) + m for m in number_by_plan(panel, entries)]
        _put_on_top(panel, banner(html))
    return missing


def set_text(button, text: str) -> None:
    """Change a numbered button's text and keep its step (the BOQ's «นำราคาไปใช้ (n รายการ)» and the like)."""
    button.setText(text)
    label = button.property("wanic_step")
    if label:
        number(button, label)


# ---- every window of the program (owner 2 Jan «ใส่ครับ» — the dialogs too) ----------------------------------------
#: picture pickers: their buttons are the choices themselves, not steps
SKIP_DIALOGS = ("OpeningPicker", "HousePicker")
_OURS = ("plugins.wanic", "core.wanic", "plugins.solid", "plugins.model_info")


def _ours(dlg) -> bool:
    from PySide6.QtWidgets import QColorDialog, QFileDialog, QFontDialog, QInputDialog, QMessageBox, QProgressDialog
    if isinstance(dlg, (QMessageBox, QFileDialog, QInputDialog, QColorDialog, QProgressDialog, QFontDialog)):
        return False
    if type(dlg).__name__ in SKIP_DIALOGS or dlg.property("wanic_steps_done"):
        return False
    p = dlg
    while p is not None:                                 # one of the program's windows, or opened from one
        if type(p).__module__.startswith(_OURS):
            return True
        p = p.parent()
    return False


def number_dialog(dlg) -> int:
    """Number the buttons of a window 1, 2, 3 … in screen order (not OK / Cancel) and put the order on top; returns
    how many were numbered."""
    from PySide6.QtWidgets import QDialogButtonBox, QFormLayout
    dlg.setProperty("wanic_steps_done", True)
    lay = dlg.layout()
    if lay is not None:
        lay.activate()

    def in_box(b):
        p = b.parentWidget()
        while p is not None and p is not dlg:
            if isinstance(p, QDialogButtonBox):
                return True
            p = p.parentWidget()
        return False
    bs = [b for b in _buttons(dlg) if not in_box(b) and not b.property("wanic_step")
          and _core(b.text()) not in _NOT_STEPS]
    # the window's own «ตกลง / สร้าง…» (accept, yes, apply) is the last step; ยกเลิก / ปิด are not steps
    ends = []
    for bb in dlg.findChildren(QDialogButtonBox):
        for b in bb.buttons():
            if bb.buttonRole(b) in (QDialogButtonBox.AcceptRole, QDialogButtonBox.YesRole,
                                    QDialogButtonBox.ApplyRole) and (b.text() or "").strip():
                ends.append(b)
    bs += ends
    if not bs:
        return 0
    for k, b in enumerate(bs, 1):
        number(b, str(k))
    first = bare(bs[0].text()).strip()
    last = bare(bs[-1].text()).strip()
    if len(bs) == 1:
        html = f"กรอกหรือเลือกค่า แล้วกด <b>1</b> {first}"
    elif len(bs) <= 6:
        html = (f"กรอกหรือเลือกค่า แล้วเริ่มที่ <b>1</b> {first} → " +
                " → ".join(f"<b>{k}</b>" for k in range(2, len(bs) + 1)))
    else:
        html = (f"กรอกหรือเลือกค่า แล้วเริ่มที่ <b>1</b> {first} → ทำตามเลขบนปุ่มไปจนถึง <b>{len(bs)}</b> {last} "
                "(ปุ่มที่ไม่ต้องใช้ข้ามได้)")
    lab = banner(html)
    from PySide6.QtWidgets import QBoxLayout, QGridLayout
    if isinstance(lay, QFormLayout):
        lay.insertRow(0, lab)
    elif isinstance(lay, QBoxLayout) and lay.direction() in (QBoxLayout.TopToBottom, QBoxLayout.BottomToTop):
        lay.insertWidget(0, lab)
    elif isinstance(lay, QGridLayout):
        lab.setParent(dlg)                               # a grid: the line on its own row above everything
        items = [(lay.itemAt(i), lay.getItemPosition(i)) for i in range(lay.count())]
        for it, _pos in items:
            lay.removeItem(it)
        cols = max((c + cs for _it, (_r, c, _rs, cs) in items), default=1)
        lay.addWidget(lab, 0, 0, 1, cols)
        for it, (r_, c, rs, cs) in items:
            lay.addItem(it, r_ + 1, c, rs, cs)
    elif isinstance(lay, QBoxLayout):                    # side by side: on top of the first column
        for i in range(lay.count()):
            sub = lay.itemAt(i).layout()
            if isinstance(sub, QBoxLayout) and sub.direction() == QBoxLayout.TopToBottom:
                sub.insertWidget(0, lab)
                break
            w_ = lay.itemAt(i).widget()
            if w_ is not None and isinstance(w_.layout(), QBoxLayout) and \
                    w_.layout().direction() == QBoxLayout.TopToBottom:
                w_.layout().insertWidget(0, lab)
                break
        else:
            lab.deleteLater()
    return len(bs)


#: closing a window is not a step of the work
_NOT_STEPS = {"ปิด", "ยกเลิก", "Close", "Cancel", "ปิดหน้าต่าง"}

_FILTER = None


def install() -> None:
    """Number every window of the program when it first shows (once per run, for the whole application)."""
    global _FILTER
    if _FILTER is not None:
        return
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication, QDialog
    app = QApplication.instance()
    if app is None:
        return

    class _Show(QObject):
        def eventFilter(self, obj, ev):                 # noqa: N802 — Qt's name
            if ev.type() == QEvent.Show and isinstance(obj, QDialog):
                try:
                    if _ours(obj):
                        number_dialog(obj)
                except Exception:                          # noqa: BLE001 — never in the way of a window
                    pass
            return False
    _FILTER = _Show(app)
    app.installEventFilter(_FILTER)
