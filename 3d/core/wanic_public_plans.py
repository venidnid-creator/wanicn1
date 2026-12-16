"""แบบอาคารของรัฐที่แจกประชาชน (owner, 16 Dec):

* ข้อ 1.1 «ให้มีเฉพาะแบบอาคาร ของกรมโยธาธิการและผังเมืองที่แจกให้กับประชาชน ทุกแบบเข้ามาอยู่ในนี้» —
  every design of townsquare.dpt.go.th/arch (wanic_public_plans_data.DPT, 103 designs);
* ข้อ 1.2 «อาคารราชการ … ที่ทำการอำเภอ ที่ทำการจังหวัด ที่ทำการ อบต ที่ทำการเทศบาล ที่ทำการ อบจ.
  ที่ทำการสำนักงานที่ดิน และส่วนราชการอื่น ๆ» — GOV below, each with the agency's standard design it follows.

The agencies publish their designs as scanned drawings (no lines, no text a program can read), so the room
layout of each design is read off its plan sheet by hand into ``LAYOUTS`` (front = y 0, x to the right, as
wanic_house_gallery.SAMPLES): the grid, the rooms, the floor level. A design whose plan is not read in yet is
listed with its picture, area, price and the link to the agency's drawings, and the model is not built from a
guess. The structure of every model is designed by the program (wanic_autodesign) to pass — the agency's own
structural sheets stay the reference for the site engineer."""

from __future__ import annotations

from core import wanic_public_plans_data as _D

HALL, LIVING, PORCH, STAIR = "โถงทางเดิน", "ห้องนั่งเล่น", "ระเบียง", "บันได"
BED, BATH, KITCHEN, DINING, STORE = "ห้องนอน", "ห้องน้ำ", "ห้องครัว", "ห้องรับประทานอาหาร", "ห้องเก็บของ"
LAUNDRY, OFFICE, MEETING = "ห้องซักล้าง", "ห้องทำงาน", "ห้องประชุม"

GROUPS = {
    "dpt_house": "แบบบ้านพักอาศัย — กรมโยธาธิการและผังเมือง",
    "dpt_row": "แบบตึกแถว — กรมโยธาธิการและผังเมือง",
    "dpt_temple": "แบบศาสนสถาน — กรมโยธาธิการและผังเมือง",
    "gov_district": "ที่ว่าการอำเภอ",
    "gov_province": "ศาลากลางจังหวัด / ที่ทำการจังหวัด",
    "gov_sao": "ที่ทำการองค์การบริหารส่วนตำบล (อบต.)",
    "gov_muni": "สำนักงานเทศบาล",
    "gov_pao": "ที่ทำการองค์การบริหารส่วนจังหวัด (อบจ.)",
    "gov_land": "สำนักงานที่ดิน (กรมที่ดิน)",
    "gov_other": "ส่วนราชการอื่น ๆ",
}
DPT_GROUPS = ("dpt_house", "dpt_row", "dpt_temple")
GOV_GROUPS = tuple(k for k in GROUPS if k.startswith("gov_"))

#: อาคารราชการ (ข้อ 1.2): the standard designs found (16 Dec) — the source each follows, its drawings' link
GOV = [
    dict(code="GOV-LAND-M", group="gov_land", title="อาคารสำนักงานที่ดิน ขนาดกลาง (แบบเลขที่ 13-58)",
         category="แบบมาตรฐานกรมที่ดิน · ฝ่ายแบบแผนและควบคุมการก่อสร้าง กองพัสดุ", area=1293.0, floors=2, price=0,
         detail="อาคาร 2 ชั้น พื้นที่ 1,293 ตร.ม.", url="https://www.yotathai.com/yotanews/standard-department-lands",
         pdf=["https://data.yotathai.org/d/8a399x.pdf"], boq=[], image=""),
    dict(code="GOV-LAND-L", group="gov_land", title="อาคารสำนักงานที่ดิน ขนาดใหญ่",
         category="แบบมาตรฐานกรมที่ดิน · ฝ่ายแบบแผนและควบคุมการก่อสร้าง กองพัสดุ", area=0.0, floors=2, price=0,
         detail="", url="https://www.yotathai.com/yotanews/standard-department-lands",
         pdf=["https://data.yotathai.org/d/7y95hv.pdf"], boq=[], image=""),
    dict(code="GOV-LAND-X", group="gov_land", title="อาคารสำนักงานที่ดิน ขนาดพิเศษ",
         category="แบบมาตรฐานกรมที่ดิน · ฝ่ายแบบแผนและควบคุมการก่อสร้าง กองพัสดุ", area=0.0, floors=2, price=0,
         detail="", url="https://www.yotathai.com/yotanews/standard-department-lands",
         pdf=["https://data.yotathai.org/d/xfvams.pdf"], boq=[], image=""),
    dict(code="GOV-SAO-1", group="gov_sao", title="อาคารสำนักงาน อบต. (แบบ อบต.ตับเต่า จ.เชียงราย)",
         category="แบบก่อสร้างของ อบต. ที่เผยแพร่ (โยธาไทย)", area=0.0, floors=2, price=0, detail="",
         url="https://www.yotathai.com/yotanews/plan-building-tambol", pdf=[], boq=[], image=""),
    dict(code="GOV-PAO-1", group="gov_pao", title="อาคารสำนักงาน ค.ส.ล. 2 ชั้น (อบจ.นครราชสีมา)",
         category="ออกแบบโดย มหาวิทยาลัยเทคโนโลยีสุรนารี ให้ อบจ.นครราชสีมา", area=0.0, floors=2, price=0,
         detail="", url="https://www.yotathai.com/plan", pdf=[], boq=[], image=""),
    dict(code="GOV-OFFICE-S", group="gov_other", title="อาคารสำนักงานขนาดย่อย (กรมชลประทาน)",
         category="สำนักออกแบบวิศวกรรมและสถาปัตยกรรม กรมชลประทาน", area=0.0, floors=1, price=0, detail="",
         url="https://www.yotathai.com/plan/office-building", pdf=["https://data.yotathai.org/d/kdy6tz.pdf"],
         boq=[], image=""),
]

# ---------------------------------------------------------------------------------------------------------
# the layouts read off the plan sheets (front = y 0); each says which sheet it came from
# ---------------------------------------------------------------------------------------------------------

LAYOUTS = {
    # แบบที่ 5 บ้านแบบประหยัด 2 — แปลนพื้น A-04 (1:100): กริด 1–3 @ 3.50 ม. × ก–ข 4.50 ม., ยื่นรอบ 1.20 ม.,
    # พื้น +1.50 ใต้ถุนโล่ง; ห้องนอน ห้องรับแขก&เอนกประสงค์ รับประทานอาหาร ครัว ห้องน้ำ ซักล้าง ระเบียงบันไดหน้า
    "DPT-442": dict(
        sheet="A-04 แปลนพื้น", roof="gable", style="general", lift=1.50,
        floors=[[(PORCH, 4.7, 0.0, 2.8, 1.2), (LIVING, 0.0, 0.0, 4.7, 3.35), (BED, 0.0, 3.35, 4.7, 3.55),
                 (DINING, 4.7, 1.2, 4.7, 3.2), (BATH, 4.7, 4.4, 1.5, 2.5), (KITCHEN, 6.2, 4.4, 2.0, 2.5),
                 (LAUNDRY, 8.2, 4.4, 1.2, 1.4)]],
        note="มุมบ้าน 4 มุมในแบบเว้นเป็นกระบะ 1.20 × 1.20 ม. — ในโมเดลคิดรวมเป็นพื้นห้อง"),
    # แบบบ้านผู้ประสบภัย Type C — แปลนพื้นชั้นบน 1:50: กริด 1–3 (3.00 + 2.40) × A–C (3.00 + 2.40), ชั้นบน +2.40
    # ใต้ถุนโล่ง บันไดไม้ขึ้นด้านหน้า 1.00 ม.; ห้องนอน 1, 2 ห้องน้ำ 1.20 × 1.80 ชานเอนกประสงค์
    "DPT-465": dict(
        sheet="แปลนพื้นชั้นบน 1:50", roof="gable", style="general", lift=2.40,
        floors=[[(PORCH, 3.0, 0.0, 2.4, 1.0), (BED, 0.0, 1.0, 3.0, 2.4), (BED, 0.0, 3.4, 3.0, 3.0),
                 (LIVING, 3.0, 1.0, 2.4, 3.6), (HALL, 3.0, 4.6, 1.2, 1.8), (BATH, 4.2, 4.6, 1.2, 1.8)]],
        note="ชานเอนกประสงค์ของแบบ = ห้องนั่งเล่นในโมเดล", law=2),
    # แบบบ้านผู้ประสบภัย Type B — แปลนพื้น 1:50: กริด 1–3 (3.00 + 3.00) × 3.60 + 3.60 ม., พื้น +0.20,
    # ห้องนอน 1, 2 พักผ่อน ห้องน้ำ ชานหน้า–หลัง 0.60 ม.
    "DPT-464": dict(
        sheet="แปลนพื้น 1:50", roof="gable", style="general", lift=0.20,
        floors=[[(PORCH, 3.0, 0.0, 3.0, 0.6), (BED, 0.0, 0.6, 3.0, 3.6), (BED, 0.0, 4.2, 3.0, 3.6),
                 (LIVING, 3.0, 0.6, 3.0, 5.5), (HALL, 3.0, 6.1, 1.0, 1.7), (BATH, 4.0, 6.1, 2.0, 1.7),
                 (PORCH, 3.0, 7.8, 3.0, 0.6)]],
        note="ห้องพักผ่อนของแบบ = ห้องนั่งเล่นในโมเดล"),
    # แบบบ้านผู้ประสบภัย Type A — ผังพื้นชั้นใต้ถุน / ชั้นบน 1:50: 3.60 × 6.00 ม., ชั้นบน +2.50, บันไดหน้า 1.20 ม.;
    # ใต้ถุนโล่งมีห้องน้ำ 1.30 ม.; ชั้นบน ห้องนอน 1 (3.60 × 3.00) ห้องนอน 2 (2.40 × 3.00) ชานพัก
    "DPT-463": dict(
        sheet="ผังพื้นชั้นใต้ถุน + ผังพื้นชั้นบน 1:50", roof="gable", style="general", lift=0.10,
        settings={"floor_h": 2.50},
        floors=[[(STAIR, 0.0, 0.0, 2.4, 1.2), (PORCH, 2.4, 0.0, 1.2, 1.2), ("ใต้ถุน", 0.0, 1.2, 2.3, 6.0),
                 (HALL, 2.3, 1.2, 1.3, 4.0), (BATH, 2.3, 5.2, 1.3, 2.0)],
                [(STAIR, 0.0, 0.0, 2.4, 1.2), (PORCH, 2.4, 0.0, 1.2, 1.2), (BED, 0.0, 1.2, 2.4, 3.0),
                 (HALL, 2.4, 1.2, 1.2, 3.0), (BED, 0.0, 4.2, 3.6, 3.0)]],
        note="ใต้ถุนโล่ง (ไม่มีผนัง) ในโมเดลวางเป็นห้องโล่ง", law=3),
    # แบบที่ 19–21 บ้านสำหรับผู้ประสบภัย 1–3 (บ้านรวมน้ำใจไทย) — แผ่น A-01 แปลนพื้น 1:100
    "DPT-454": dict(                                 # 6.00 × 5.00 ม. พื้น +1.80 หลังคาปั้นหยา ห้องน้ำแยกนอกบ้าน
        sheet="A-01 แปลนพื้น 1:100", roof="hip", style="general", lift=1.80,
        floors=[[(PORCH, 0.0, 0.0, 3.0, 2.0), (LIVING, 0.0, 2.0, 3.0, 3.0), (BED, 3.0, 2.0, 3.0, 3.0)]],
        note="ห้องอเนกประสงค์ของแบบ = ห้องนั่งเล่นในโมเดล · ห้องน้ำภายนอก 3 ตร.ม. ของแบบไม่ได้สร้างในโมเดล",
        check=1),
    "DPT-455": dict(                                 # 4.00 × 8.00 ม. พื้น +1.00 ชาน +0.80 หลังคาจั่วชัน
        sheet="A-01 แปลนพื้น 1:100", roof="thai", style="general", lift=1.00,
        floors=[[(PORCH, 0.0, 0.0, 4.0, 2.0), (LIVING, 0.0, 2.0, 4.0, 6.0)]],
        note="พื้นภายในห้องเดียว 4.00 × 6.00 ม. (ใช้นอน/อเนกประสงค์ = ห้องนั่งเล่นในโมเดล) · ห้องน้ำภายนอก 3 ตร.ม. "
             "ไม่ได้สร้างในโมเดล", check=2),
    "DPT-456": dict(                                 # 5.00 × 5.70 ม. พื้น +0.80 หลังคาปั้นหยา ห้องน้ำภายใน
        sheet="A-01 แปลนพื้น 1:100", roof="hip", style="general", lift=0.80,
        floors=[[(LIVING, 1.8, 0.0, 3.2, 2.5), (KITCHEN, 0.0, 0.0, 1.8, 3.7), (BATH, 0.0, 3.7, 1.8, 2.0),
                 (BED, 1.8, 2.5, 3.2, 3.2)]],
        note="โถงโล่งของแบบ = ห้องนั่งเล่น · ห้องเตรียมอาหาร = ห้องครัว"),
# แบบที่ 18 บ้านไทยอนุรักษ์ไทย ภาคใต้ — A-04 แปลนพื้นชั้นล่าง / A-05 ชั้นบน 1:100: กริด 1–6 (4.00 3.50 3.00
    # 3.00 3.00) × ก–ซ (1.50 3.00 1.00 2.00 1.00 1.00 1.00), ชั้นล่าง +0.40 ลานอเนกประสงค์ใต้ถุน ชั้นบน +3.46
    "DPT-453": dict(
        sheet="A-04 แปลนพื้นชั้นล่าง + A-05 แปลนพื้นชั้นบน 1:100", roof="hip", style="tropical", lift=0.40,
        settings={"floor_h": 3.06},
        floors=[[("ลานอเนกประสงค์", 0.0, 1.5, 4.0, 8.0), ("ลานอเนกประสงค์", 4.0, 4.5, 3.5, 5.0),
                 (KITCHEN, 7.5, 5.5, 4.0, 3.0), (STAIR, 7.5, 8.5, 3.0, 2.0), (HALL, 10.5, 8.5, 1.0, 2.0),
                 (DINING, 11.5, 5.5, 3.5, 5.0), ("ที่จอดรถ", 10.5, 0.0, 6.0, 4.5)],
                [(BED, 0.0, 1.5, 4.0, 3.5), (HALL, 0.0, 5.0, 4.0, 1.0), (BED, 0.0, 6.0, 4.0, 3.5),
                 (HALL, 4.0, 4.5, 6.5, 1.5),
                 (BATH, 4.0, 6.0, 1.8, 3.5), (KITCHEN, 5.8, 6.0, 3.2, 2.5), (STORE, 5.8, 8.5, 1.7, 1.0),
                 (HALL, 9.0, 6.0, 1.5, 2.5), (STAIR, 7.5, 8.5, 3.0, 2.0), (PORCH, 4.0, 9.5, 3.5, 1.0),
                 (LIVING, 10.5, 4.5, 6.0, 6.0), (PORCH, 11.5, 3.0, 4.0, 1.5)]],
        note="ห้องเก็บของใต้บันไดชั้นล่างรวมในช่องบันได · ห้องอเนกประสงค์ชั้นบน = ห้องนั่งเล่น · "
             "เตรียมอาหารชั้นบน = ห้องครัว (อยู่กลางบ้าน ไม่มีช่องเปิดสู่ภายนอก ตามแบบ)", law=1),
# แบบที่ 17 บ้านไทยอนุรักษ์ไทย ภาคอิสาน — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–5 (3.00 3.00 3.00 3.50)
    # × ก–ฉ (2.50 2.50 3.00 2.00 4.00), ชั้นล่าง +0.20 พื้นที่เอนกประสงค์ใต้ถุน จอดรถ ชั้นบน +3.80
    "DPT-452": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="gable", style="tropical", lift=0.20,
        settings={"floor_h": 3.60},
        floors=[[(STAIR, 0.0, 2.5, 3.0, 5.5), ("ลานอเนกประสงค์", 3.0, 2.5, 6.0, 7.5), (BATH, 0.0, 8.0, 3.0, 2.0),
                 (DINING, 0.0, 10.0, 6.0, 4.0), (KITCHEN, 6.0, 10.0, 3.0, 4.0), ("ที่จอดรถ", 9.0, 0.0, 3.5, 5.0)],
                [(STAIR, 0.0, 2.5, 3.0, 5.5), ("ชาน", 3.0, 2.5, 6.0, 5.5), (BATH, 0.0, 8.0, 3.0, 2.0),
                 ("ชาน", 3.0, 8.0, 6.0, 2.0), (BED, 0.0, 10.0, 6.0, 4.0), (BED, 6.0, 10.0, 3.0, 4.0),
                 (LIVING, 9.0, 0.0, 3.5, 5.0)]],
        note="ห้องพักผ่อน-รับแขกชั้นบน = ห้องนั่งเล่น (อยู่เหนือที่จอดรถ)"),
# แบบที่ 16 บ้านไทยอนุรักษ์ไทย ภาคเหนือ — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–8 (3.00 1.00 2.00 2.00
    # 2.00 1.00 3.00) × ก–ช (2.00 4.00 2.80 2.20 2.50 3.50), ชั้นล่าง +0.20 ใต้ถุน จอดรถ ชั้นบน +3.45
    "DPT-451": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="gable", style="tropical", lift=0.20,
        settings={"floor_h": 3.25},
        floors=[[(KITCHEN, 3.0, 13.5, 3.0, 3.5), (DINING, 6.0, 13.5, 5.0, 3.5), (STAIR, 10.0, 8.8, 4.0, 2.2),
                 (STORE, 10.0, 7.0, 4.0, 1.8), ("ที่จอดรถ", 0.0, 2.0, 4.0, 9.0), ("ใต้ถุน", 4.0, 2.0, 6.0, 11.5),
                 ("ใต้ถุน", 10.0, 2.0, 4.0, 5.0)],
                [(BED, 0.0, 8.0, 4.0, 3.0), (BATH, 0.0, 6.0, 4.0, 2.0), (BED, 0.0, 2.0, 4.0, 4.0),
                 (HALL, 4.0, 2.0, 6.0, 11.5), (BED, 3.0, 13.5, 5.4, 3.5), (BATH, 8.4, 13.5, 2.6, 3.5),
                 (STAIR, 10.0, 8.8, 4.0, 2.2), (BATH, 10.0, 7.0, 4.0, 1.8), (LIVING, 10.0, 2.0, 4.0, 5.0),
                 ("ชาน", 6.0, 0.0, 2.5, 2.0)]],
        note="ชานกลางบ้านชั้นบน = โถง ส่วนรับแขก (เอนกประสงค์) = ห้องนั่งเล่น"),
# แบบที่ 15 บ้านไทยอนุรักษ์ไทย ภาคกลาง — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–8 (3.00 1.00 2.00 2.00
    # 2.00 1.00 3.00) × ก–ช (2.00 4.00 2.80 2.20 2.50 3.50), ชั้นล่างใต้ถุนโล่ง จอดรถ ชั้นบน +3.45
    "DPT-450": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="gable", style="tropical", lift=0.20,
        settings={"floor_h": 3.25},
        floors=[[(STAIR, 10.0, 8.8, 4.0, 2.2), (STORE, 10.0, 7.0, 4.0, 1.8), ("ที่จอดรถ", 0.0, 2.0, 4.0, 9.0),
                 ("ใต้ถุน", 4.0, 2.0, 6.0, 11.5), ("ใต้ถุน", 3.0, 13.5, 8.0, 3.5), ("ใต้ถุน", 10.0, 2.0, 4.0, 5.0)],
                [(DINING, 3.0, 13.5, 5.0, 3.5), (KITCHEN, 8.0, 13.5, 3.0, 3.5), (BED, 0.0, 8.0, 4.0, 3.0),
                 (BATH, 0.0, 6.0, 4.0, 2.0), (BED, 0.0, 2.0, 4.0, 4.0), (HALL, 4.0, 2.0, 6.0, 11.5),
                 (STAIR, 10.0, 8.8, 4.0, 2.2), (BATH, 10.0, 7.0, 4.0, 1.8), (LIVING, 10.0, 2.0, 4.0, 5.0),
                 ("ชาน", 6.0, 0.0, 2.5, 2.0)]],
        note="ชานกลางบ้านชั้นบน = โถง ส่วนรับแขก (เอนกประสงค์) = ห้องนั่งเล่น ครัวและที่ทานอาหารอยู่ชั้นบน"),
# แบบที่ 14 บ้านครอบครัวไทยเป็นสุข 8 — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–7 (5.50 4.00 1.00 2.00 3.00 1.00)
    # × ก–ช (7.00 5.00 1.00 2.00 3.00 1.00), ชั้นล่าง +0.60 ชั้นบน +4.10 ระเบียงบนที่จอดรถ
    "DPT-449": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="hip", style="tropical", lift=0.60,
        settings={"floor_h": 3.50},
        floors=[[("ลานซักล้าง", 0.0, 18.0, 4.9, 1.9), ("ห้องคนรับใช้", 0.0, 15.0, 2.5, 3.0),
                 (KITCHEN, 2.5, 15.0, 2.4, 3.0), (BATH, 0.0, 13.0, 1.6, 2.0), (HALL, 1.6, 13.0, 3.3, 2.0),
                 ("ชาน", 0.0, 12.0, 4.9, 1.0), (DINING, 5.5, 15.0, 4.0, 4.0), (STAIR, 9.5, 15.0, 3.0, 4.5),
                 (BED, 12.5, 15.0, 4.0, 4.0), (BATH, 14.4, 12.8, 2.1, 2.2), (LIVING, 5.5, 12.0, 4.0, 3.0),
                 (HALL, 9.5, 12.8, 4.9, 2.2), (LIVING, 9.5, 7.0, 7.0, 5.8), (PORCH, 11.5, 6.0, 5.0, 1.0),
                 ("ที่จอดรถ", 10.5, 0.0, 5.0, 6.0)],
                [(BED, 5.5, 15.0, 4.0, 4.0), (STAIR, 9.5, 15.0, 3.0, 4.5), (BED, 12.5, 15.0, 4.0, 4.0),
                 (BATH, 5.5, 12.0, 2.2, 3.0), ("ห้องพระ", 7.7, 12.0, 1.8, 3.0), (HALL, 9.5, 12.0, 4.9, 3.0),
                 (BATH, 14.4, 12.0, 2.1, 3.0), (BED, 9.5, 7.0, 4.9, 5.0), (BATH, 14.4, 9.0, 2.1, 3.0),
                 ("ชาน", 10.5, 0.0, 5.0, 7.0)]],
        note="ส่วนพักผ่อน/ห้องรับแขก = ห้องนั่งเล่น ห้องรับรองแขก = ห้องนอน ระเบียงชั้นบนอยู่เหนือที่จอดรถ"),
# แบบที่ 13 บ้านครอบครัวไทยเป็นสุข 7 — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–4 (4.00 2.50 5.30)
    # × ก–ง (2.00 4.00 4.00 +1.10), ชั้นล่าง +0.45 ชั้นบน +4.05 หลังคาปั้นหยา
    "DPT-448": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="hip", style="tropical", lift=0.45,
        settings={"floor_h": 3.60},
        floors=[[(DINING, 0.0, 6.0, 4.0, 5.0), (KITCHEN, 4.0, 6.0, 2.5, 5.0), (KITCHEN, 6.5, 9.0, 3.1, 2.0),
                 ("ห้องทำงาน", 6.5, 6.0, 3.1, 2.0), (HALL, 6.5, 8.0, 3.1, 1.0), (BATH, 9.6, 9.0, 2.2, 2.0), ("ห้องแม่บ้าน", 9.6, 6.0, 2.2, 3.0),
                 ("ลานซักล้าง", 9.6, 11.0, 2.2, 1.4), (STAIR, 4.0, 3.0, 2.5, 3.0), (BATH, 4.0, 2.0, 2.5, 1.0),
                 (LIVING, 0.0, 2.0, 4.0, 4.0), ("ชาน", 0.0, 0.0, 6.5, 2.0), ("ที่จอดรถ", 6.5, 1.0, 5.3, 5.0)],
                [(BED, 0.0, 2.0, 4.0, 6.1), (BATH, 0.0, 8.1, 4.0, 2.3), (HALL, 4.0, 6.0, 2.5, 5.0),
                 (HALL, 6.5, 6.0, 1.8, 3.0), (STAIR, 4.0, 3.0, 2.5, 3.0), (BATH, 6.5, 9.0, 1.8, 2.0),
                 (BED, 8.3, 7.5, 3.5, 3.5), (BATH, 8.3, 6.0, 3.5, 1.5), (BED, 6.5, 2.0, 5.3, 4.0),
                 (PORCH, 0.0, 0.0, 4.0, 2.0)]],
        law=1, note="ส่วนเตรียมอาหาร = ห้องครัว (ต่อกับที่ทานอาหาร) ห้องเก็บของรวมในห้องแม่บ้าน ห้องทำงานมีหน้าต่างเปิดสู่ที่จอดรถตามแบบ"),
# แบบที่ 12 บ้านครอบครัวไทยเป็นสุข 6 — แปลนพื้นชั้นล่าง/ชั้นบน 1:100: กริด 1–5 (2.50 4.00 2.00 3.00)
    # × ก–จ' (1.80 3.70 2.20 3.70 2.00), ชั้นล่าง +0.60 ชั้นบน +4.00 หลังคาปั้นหยา
    "DPT-447": dict(
        sheet="แปลนพื้นชั้นล่าง + แปลนพื้นชั้นบน 1:100", roof="hip", style="tropical", lift=0.60,
        settings={"floor_h": 3.40},
        floors=[[("ชาน", 0.0, 7.0, 2.5, 4.4), (DINING, 2.5, 7.0, 4.0, 4.4), (HALL, 6.5, 7.0, 2.0, 2.5),
                 (KITCHEN, 6.5, 9.5, 4.6, 1.9), (KITCHEN, 6.5, 11.4, 4.6, 2.8), (BATH, 8.5, 7.0, 2.6, 2.5),
                 (HALL, 2.5, 5.5, 6.0, 1.5), (STAIR, 8.5, 4.4, 3.0, 2.6), (LIVING, 2.0, 1.0, 4.5, 4.5),
                 ("ชาน", 2.5, 0.0, 4.0, 1.0), ("ที่จอดรถ", 6.5, 1.0, 5.0, 3.4)],
                [(BED, 2.0, 7.0, 4.0, 3.4), (BATH, 6.0, 8.2, 2.5, 2.2), (BED, 8.5, 7.0, 3.0, 3.4),
                 (BATH, 2.0, 4.4, 2.6, 2.6), (HALL, 4.6, 4.4, 3.9, 2.6), (HALL, 6.0, 7.0, 2.5, 1.2), (STAIR, 8.5, 4.4, 3.0, 2.6),
                 (BED, 2.0, 1.0, 4.5, 3.4), (LIVING, 6.5, 1.0, 3.0, 3.4)]],
        note="ส่วนเตรียมอาหาร = ห้องครัว ส่วนพักผ่อนชั้นล่าง = โถง ห้องรับแขก/ส่วนพักผ่อนชั้นบน = ห้องนั่งเล่น"),
}


def entries(group=None) -> list:
    """All designs (1.1 the DPT, 1.2 the government ones), or those of one group."""
    allx = list(_D.DPT) + GOV
    return [e for e in allx if group is None or e["group"] == group]


def entry(code) -> dict | None:
    return next((e for e in entries() if e["code"] == code), None)


def has_layout(code) -> bool:
    return code in LAYOUTS


def is_public(code) -> bool:
    return isinstance(code, str) and (code.startswith("DPT-") or code.startswith("GOV-"))


def label(e) -> str:
    """The list's line: name · area · storeys · price, and whether the model can be built yet."""
    bits = [e["title"]]
    if e.get("area"):
        bits.append(f"{e['area']:,.0f} ตร.ม.")
    if e.get("floors"):
        bits.append(f"{e['floors']} ชั้น")
    if e.get("price"):
        bits.append(f"ราคา {e['price']:,.0f} บาท")
    return " · ".join(bits) + ("" if has_layout(e["code"]) else " (ยังไม่ได้ถอดแปลน — ดูแบบต้นฉบับ)")


def sample(code) -> dict:
    """The layout as a wanic_house_gallery sample (house_data builds it like any catalogue house)."""
    e, L = entry(code), LAYOUTS[code]
    return dict(name=e["title"], floors=L["floors"], prefer=L.get("prefer"), style=L.get("style", "general"),
                roof=L.get("roof", "gable"), carport="", lift=L.get("lift"), settings=L.get("settings"), source=e,
                sheet=L.get("sheet"),
                note=L.get("note", ""))


def law_lines(code) -> list:
    """The rooms of the agency's own design that fall short of กฎกระทรวงฉบับที่ 55 — kept as the design
    (``LAYOUTS[code]["law"]`` counts them), told to the user before building."""
    from core import wanic_house_gallery as G
    if not has_layout(code):
        return []
    return [f"แบบต้นฉบับของกรมฯ: {t}" for t in G.room_law(G.house_data(code))]


def thumb_path(code) -> str:
    from pathlib import Path
    return str(Path(__file__).resolve().parents[1] / "resources" / "publicplans" / f"{code}.jpg")


def source_lines(code) -> list:
    """What the model was built from — for the panel and the drawings' notes."""
    e = entry(code) or {}
    L = LAYOUTS.get(code) or {}
    out = [f"แบบต้นฉบับ: {e.get('title', code)} — {e.get('category', '')}".rstrip(" —"),
           f"ดูและดาวน์โหลดแบบ: {e.get('url', '')}"]
    if L.get("sheet"):
        out.append(f"ผังห้องถอดจากแผ่น {L['sheet']} · โครงสร้างออกแบบใหม่ให้ผ่านโดยโปรแกรม")
    if L.get("note"):
        out.append(L["note"])
    out += law_lines(code)
    return out
