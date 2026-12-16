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
