"""1.3 อาคารพาณิชย์ โรงงาน โกดัง (owner, 25 Dec «ผมต้องให้เพิ่ม โรงงาน ซ่อม รถ โรงงานรับซื้อของเก่า โกดัง ,
ร้านกาแฟ น่ารัก ๆ หลายแบบ , ร้านกาแฟ ร้านสะดวกซื้อ หลายแบบ ประมาณ 20 แบบเข้ามาให้ผู้ใช้ได้เลือก» +
«เพิ่มเป็นเมนูใหม่ ได้เลย»).

These are the program's own designs, not copied from any company's or chain's drawings: the room layout
(front = y 0, x to the right, as wanic_public_plans.LAYOUTS), the storey height and the use for the loads.
The structure of every model is designed by the program (wanic_autodesign) to pass, like any sample.

A large open floor (a workshop, a warehouse) is laid as pieces of one name on the column grid — the builder
puts no wall between two pieces of the same name (wanic_building), so the bay stays open and the columns
stand on the grid. The use sets the floor live load (กฎกระทรวงกำหนดการออกแบบโครงสร้างอาคาร … พ.ศ. 2566
ข้อ 11, wanic_calc.OCCUPANCY): workshops, scrap yards and warehouses = คลังสินค้า โรงงาน 500 กก./ตร.ม.,
the cafés and the shops = อาคารพาณิชย์ พื้นที่ขายปลีก 400 กก./ตร.ม. (the larger of the shop loads)."""

from __future__ import annotations

BATH, STORE, OFFICE, KITCHEN, PORCH, HALL, STAIR = ("ห้องน้ำ", "ห้องเก็บของ", "ห้องทำงาน", "ห้องครัว", "ระเบียง",
                                                   "โถงทางเดิน", "บันได")
BED, LIVING = "ห้องนอน", "ห้องนั่งเล่น"
REPAIR, PAINT, YARD, SORT = "พื้นที่ซ่อมรถ", "ห้องพ่นสี", "ลานรับซื้อ", "พื้นที่คัดแยก"
WARE, LOAD = "คลังสินค้า", "ลานขนถ่ายสินค้า"
CAFE, BAR = "พื้นที่นั่งร้านกาแฟ", "เคาน์เตอร์บาร์กาแฟ"
TERRACE = PORCH                                    # ชานนั่งหน้าร้าน: an open terrace (no door)
SHOP, PARK = "พื้นที่ขายสินค้า", "ที่จอดรถ"

GROUPS = {
    "biz_garage": "อู่ซ่อมรถ / ศูนย์บริการรถยนต์",
    "biz_scrap": "โรงรับซื้อของเก่า",
    "biz_ware": "โกดัง / คลังสินค้า",
    "biz_cafe": "ร้านกาแฟ / คาเฟ่",
    "biz_store": "ร้านสะดวกซื้อ / มินิมาร์ท / ร้านค้า",
}
BIZ_GROUPS = tuple(GROUPS)
CATEGORY = "แบบของโปรแกรม WANICNSURVEY (ออกแบบใหม่ ไม่ได้คัดลอกแบบของบริษัทหรือร้านใด)"


def grid(name, x0, y0, nx, ny, sx, sy) -> list:
    """One open space of ``nx × ny`` bays (``sx × sy`` m) — pieces of one name, no walls inside."""
    return [(name, round(x0 + i * sx, 3), round(y0 + j * sy, 3), sx, sy) for i in range(nx) for j in range(ny)]


def _d(code, group, title, detail, floors, roof="gable", style="general", h=3.0, use="warehouse", lift=0.15,
       extra=None, note=""):
    s = {"floor_h": h, "building_kind": "public"}
    s.update(extra or {})
    return code, dict(code=code, group=group, title=title, category=CATEGORY, area=0.0, floors=len(floors),
                      price=0, detail=detail, url="", pdf=[], boq=[], image=""), \
        dict(sheet="แบบของโปรแกรม", roof=roof, style=style, lift=lift, use=use, settings=s, floors=floors,
             note=note)


_ALL = [
    # ---- อู่ซ่อมรถ ----
    _d("BIZ-GAR-1", "biz_garage", "อู่ซ่อมรถเล็ก 2 ช่องซ่อม + สำนักงาน",
       "พื้นที่ซ่อม 2 ช่อง (ช่องละ 4.00 × 8.00 ม.) สำนักงานรับรถ ห้องเก็บอะไหล่ ห้องน้ำ · สูง 4.50 ม.",
       [grid(REPAIR, 0, 0, 2, 2, 4.0, 4.0) + [(OFFICE, 8.0, 0, 3.0, 4.0), (STORE, 8.0, 4.0, 3.0, 2.0),
                                             (BATH, 8.0, 6.0, 3.0, 2.0)]], h=4.5, style="modern"),
    _d("BIZ-GAR-2", "biz_garage", "อู่ซ่อมรถ 4 ช่องซ่อม + สำนักงาน 2 ชั้น",
       "พื้นที่ซ่อม 4 ช่อง 16.00 × 8.00 ม. ชั้นล่างห้องรับรถ ห้องน้ำ ชั้นบนสำนักงาน · สูง 4.50 ม.",
       [grid(REPAIR, 0, 0, 4, 2, 4.0, 4.0) + [(OFFICE, 16.0, 0, 4.0, 4.0), (HALL, 16.0, 4.0, 2.0, 4.0),
                                             (STAIR, 18.0, 4.0, 2.0, 2.5), (BATH, 18.0, 6.5, 2.0, 1.5)],
        [(OFFICE, 16.0, 0, 4.0, 4.0), (HALL, 16.0, 4.0, 2.0, 4.0), (STAIR, 18.0, 4.0, 2.0, 2.5),
         (BATH, 18.0, 6.5, 2.0, 1.5)]], h=4.5, style="modern",
       note="ชั้นบนเฉพาะส่วนสำนักงาน (พื้นที่ซ่อมสูงโล่งชั้นเดียว)"),
    _d("BIZ-GAR-3", "biz_garage", "อู่เคาะพ่นสีรถยนต์ (มีห้องพ่นสีแยก)",
       "พื้นที่เคาะ 2 ช่อง ห้องพ่นสีปิด 4.00 × 8.00 ม. (ประตูออกด้านหน้าของตัวเอง) สำนักงาน ห้องเก็บสี ห้องน้ำ · สูง 4.50 ม.",
       [grid(REPAIR, 0, 0, 2, 2, 4.0, 4.0) + [(OFFICE, 8.0, 0, 3.0, 3.0), (STORE, 8.0, 3.0, 3.0, 3.0),
                                             (BATH, 8.0, 6.0, 3.0, 2.0), (PAINT, 11.0, 0, 4.0, 8.0)]],
       h=4.5, roof="shed", style="modern",
       note="ห้องพ่นสีต้องมีระบบระบายอากาศและกรองไอสีตามที่ราชการกำหนด — ระบบนี้ไม่ได้ออกแบบในโมเดล"),
    _d("BIZ-GAR-4", "biz_garage", "ร้านเปลี่ยนยาง-ถ่ายน้ำมันเครื่อง 3 ช่อง",
       "ช่องบริการ 3 ช่อง 12.00 × 6.00 ม. ห้องเก็บยาง เคาน์เตอร์รับรถ ห้องน้ำ · สูง 4.00 ม.",
       [grid(REPAIR, 0, 0, 3, 2, 4.0, 3.0) + [(OFFICE, 12.0, 0, 3.0, 3.0), (STORE, 12.0, 3.0, 3.0, 1.5),
                                             (BATH, 12.0, 4.5, 3.0, 1.5)]], h=4.0, roof="mini1", style="modern"),
    # ---- โรงรับซื้อของเก่า ----
    _d("BIZ-SCR-1", "biz_scrap", "โรงรับซื้อของเก่าขนาดเล็ก (โรงเรือนโล่ง + สำนักงานชั่งน้ำหนัก)",
       "โรงเรือน 12.00 × 12.00 ม. ลานรับซื้อและคัดแยก สำนักงานชั่ง ห้องน้ำ · สูง 5.00 ม.",
       [grid(YARD, 0, 0, 2, 2, 6.0, 6.0) + [(OFFICE, 12.0, 0, 3.0, 3.0), (BATH, 12.0, 3.0, 3.0, 2.0)]],
       h=5.0, style="general"),
    _d("BIZ-SCR-2", "biz_scrap", "โรงรับซื้อของเก่า + พื้นที่คัดแยก + ห้องเก็บของมีค่า",
       "ลานรับซื้อ 12.00 × 12.00 ม. พื้นที่คัดแยก 6.00 × 12.00 ม. ห้องเก็บโลหะ สำนักงาน · สูง 5.00 ม.",
       [grid(YARD, 0, 0, 2, 2, 6.0, 6.0) + grid(SORT, 12.0, 0, 1, 2, 6.0, 6.0)
        + [(OFFICE, 18.0, 0, 3.0, 4.0), (STORE, 18.0, 4.0, 3.0, 5.0), (BATH, 18.0, 9.0, 3.0, 3.0)]],
       h=5.0, style="general"),
    _d("BIZ-SCR-3", "biz_scrap", "โรงรับซื้อของเก่าขนาดใหญ่ 18 × 24 ม. (รถบรรทุกเข้าได้)",
       "โรงเรือนโล่ง 18.00 × 24.00 ม. ช่วงเสา 6.00 ม. สำนักงาน 2 ห้อง ห้องน้ำ ห้องเก็บโลหะ · สูง 6.00 ม.",
       [grid(YARD, 0, 0, 3, 4, 6.0, 6.0) + [(OFFICE, 18.0, 0, 4.0, 4.0), (OFFICE, 18.0, 4.0, 4.0, 4.0),
                                           (BATH, 18.0, 8.0, 4.0, 3.0), (STORE, 18.0, 11.0, 4.0, 4.0),
                                           (STORE + " (โลหะ)", 18.0, 15.0, 4.0, 9.0)]],
       h=6.0, style="general"),
    # ---- โกดัง ----
    _d("BIZ-WH-1", "biz_ware", "โกดังเก็บสินค้าขนาดเล็ก 8 × 12 ม.",
       "คลังสินค้า 8.00 × 12.00 ม. ช่วงเสา 4.00 × 6.00 ม. ห้องน้ำ · สูง 5.00 ม.",
       [grid(WARE, 0, 0, 2, 2, 4.0, 6.0) + [(BATH, 8.0, 0, 2.0, 2.0)]], h=5.0, roof="shed"),
    _d("BIZ-WH-2", "biz_ware", "โกดัง 12 × 18 ม. + สำนักงานหน้าโกดัง",
       "คลังสินค้า 12.00 × 18.00 ม. สำนักงาน 2 ห้อง ห้องน้ำ ลานขนถ่ายหน้าโกดัง · สูง 6.00 ม.",
       [[(LOAD, 0, 0, 6.0, 3.0), (LOAD, 6.0, 0, 6.0, 3.0)] + grid(WARE, 0, 3.0, 2, 3, 6.0, 6.0)
        + [(OFFICE, 12.0, 0, 4.0, 4.0), (OFFICE, 12.0, 4.0, 4.0, 4.0), (BATH, 12.0, 8.0, 4.0, 2.5)]],
       h=6.0),
    _d("BIZ-WH-3", "biz_ware", "โกดังกระจายสินค้า 18 × 30 ม. + สำนักงาน 2 ชั้น",
       "คลังสินค้า 18.00 × 30.00 ม. ช่วงเสา 6.00 ม. สำนักงานด้านหน้า 2 ชั้น · สูงชั้นละ 4.00 ม.",
       [grid(WARE, 0, 0, 3, 5, 6.0, 6.0) + [(OFFICE, 18.0, 0, 4.0, 4.0), (STAIR, 18.0, 4.0, 2.0, 2.5),
                                           (HALL, 20.0, 4.0, 2.0, 5.0), (BATH, 18.0, 6.5, 2.0, 2.5)],
        [(OFFICE, 18.0, 0, 4.0, 4.0), (STAIR, 18.0, 4.0, 2.0, 2.5), (HALL, 20.0, 4.0, 2.0, 5.0),
         (BATH, 18.0, 6.5, 2.0, 2.5)]],
       h=4.0, note="คลังสินค้าเป็นพื้นที่ชั้นเดียว (ชั้นบนเฉพาะสำนักงาน)"),
    _d("BIZ-WH-4", "biz_ware", "โกดังให้เช่า 3 ห้อง (ห้องละ 6 × 12 ม.)",
       "โกดัง 3 ห้องติดกัน ห้องละ 6.00 × 12.00 ม. แยกผนัง ห้องน้ำแต่ละห้อง · สูง 5.00 ม.",
       [[r for i, nm in enumerate((WARE + " 1", WARE + " 2", WARE + " 3"))
         for r in grid(nm, i * 6.0, 0, 1, 2, 6.0, 5.0) + [(BATH + f" {i + 1}", i * 6.0, 10.0, 6.0, 2.0)]]],
       h=5.0),
    # ---- ร้านกาแฟ ----
    _d("BIZ-CAFE-1", "biz_cafe", "คาเฟ่มินิมอลขาว 6 × 8 ม. (ชานไม้หน้าร้าน)",
       "ที่นั่ง 20 ที่ บาร์กาแฟ ห้องเตรียม ห้องน้ำ ชานนั่งหน้าร้าน 2.00 ม. · สูง 3.20 ม.",
       [[(TERRACE, 0, 0, 6.0, 2.0)] + grid(CAFE, 0, 2.0, 2, 1, 3.0, 4.0)
        + [(BAR, 0, 6.0, 3.0, 2.0), (KITCHEN, 3.0, 6.0, 1.5, 2.0), (BATH, 4.5, 6.0, 1.5, 2.0)]],
       roof="mini1", style="whitewood", h=3.2, use="retail"),
    _d("BIZ-CAFE-2", "biz_cafe", "คาเฟ่ไม้สไตล์ญี่ปุ่น หลังคาจั่วต่ำ",
       "ที่นั่ง 24 ที่ บาร์ไม้ ห้องเตรียม ห้องน้ำ ชานไม้รอบร้าน · สูง 3.00 ม.",
       [[(TERRACE, 0, 0, 8.0, 1.5)] + grid(CAFE, 0, 1.5, 2, 1, 4.0, 4.5)
        + [(BAR, 0, 6.0, 4.0, 2.0), (KITCHEN, 4.0, 6.0, 2.0, 2.0), (BATH, 6.0, 6.0, 2.0, 2.0)]],
       roof="gable", style="muji", use="retail"),
    _d("BIZ-CAFE-3", "biz_cafe", "คาเฟ่นอร์ดิก หลังคาจั่วชัน (มุมถ่ายรูป)",
       "ที่นั่ง 16 ที่ บาร์กาแฟ ห้องเตรียม ห้องน้ำ ชานหน้า · สูง 3.00 ม.",
       [[(TERRACE, 0, 0, 6.0, 1.5)] + grid(CAFE, 0, 1.5, 2, 1, 3.0, 4.0)
        + [(BAR, 0, 5.5, 3.0, 2.0), (KITCHEN, 3.0, 5.5, 1.5, 2.0), (BATH, 4.5, 5.5, 1.5, 2.0)]],
       roof="nordic", style="nordic", use="retail"),
    _d("BIZ-CAFE-4", "biz_cafe", "คาเฟ่ 2 ชั้น ที่นั่งชั้นบน (โมเดิร์น)",
       "ชั้นล่างบาร์ ที่นั่ง 16 ที่ ห้องน้ำ · ชั้นบนที่นั่ง 20 ที่ ระเบียง · สูงชั้นละ 3.20 ม.",
       # the U stair of a commercial building (กฎกระทรวง 55 ข้อ 24, owner 29 Dec: two 1.20 m flights, risers ≤ 0.18 m,
       # goings 0.25 m — 3.70 m long for 3.20 m a storey) needs a 2.50 × 3.70 m room (owner 27 Dec «เสาวางกลาง
       # บันไดไม่ถูกต้อง»: in a smaller room the flights ran through the kitchen's column and under the floor beams)
       [grid(CAFE, 0, 0, 2, 1, 3.7, 3.6) + [(BAR, 0, 3.6, 3.7, 3.7), (STAIR, 3.7, 3.6, 2.5, 3.7),
                                           (KITCHEN, 6.2, 3.6, 1.2, 1.85), (BATH, 6.2, 5.45, 1.2, 1.85)],
        [(PORCH, 0, 0, 7.4, 1.5)] + grid(CAFE, 0, 1.5, 2, 1, 3.7, 2.1)
        + [(CAFE, 0, 3.6, 3.7, 3.7), (STAIR, 3.7, 3.6, 2.5, 3.7), (BATH, 6.2, 3.6, 1.2, 3.7)]],
       roof="mini4", style="modern", h=3.2, use="retail"),
    _d("BIZ-CAFE-5", "biz_cafe", "คาเฟ่ในสวน หลังคาปั้นหยา ชานรอบร้าน",
       "ที่นั่ง 30 ที่ บาร์ ห้องเตรียม ห้องน้ำชาย-หญิง ชานนั่งภายนอก 2 ด้าน · สูง 3.00 ม.",
       [[(TERRACE, 0, 0, 9.0, 2.0)] + grid(CAFE, 0, 2.0, 3, 1, 3.0, 4.5)
        + [(BAR, 0, 6.5, 3.0, 2.5), (KITCHEN, 3.0, 6.5, 3.0, 2.5), (BATH + " ชาย", 6.0, 6.5, 1.5, 2.5),
           (BATH + " หญิง", 7.5, 6.5, 1.5, 2.5), (TERRACE, 9.0, 0, 2.0, 9.0)]],
       roof="hip", style="tropical", use="retail"),
    _d("BIZ-CAFE-6", "biz_cafe", "ซุ้มกาแฟ (คีออสก์) 3 × 4 ม. หลังคาเพิง",
       "บาร์กาแฟขายหน้าร้าน ห้องเก็บของ · สูง 2.80 ม.",
       [[(BAR, 0, 0, 3.0, 2.5), (STORE, 0, 2.5, 3.0, 1.5)]], roof="shed", style="woodshed", h=2.8,
       use="retail"),
    # ---- ร้านสะดวกซื้อ ----
    _d("BIZ-MART-1", "biz_store", "มินิมาร์ท 8 × 12 ม. (หน้ากระจก)",
       "พื้นที่ขาย 8.00 × 8.00 ม. ห้องเก็บสินค้า ห้องพนักงาน ห้องน้ำ · สูง 3.50 ม.",
       [grid(SHOP, 0, 0, 2, 2, 4.0, 4.0) + [(STORE, 0, 8.0, 4.0, 4.0), (OFFICE, 4.0, 8.0, 2.0, 4.0),
                                           (BATH, 6.0, 8.0, 2.0, 4.0)]], roof="mini1", style="modern", h=3.5,
       use="retail"),
    _d("BIZ-MART-2", "biz_store", "ร้านสะดวกซื้อหัวมุม 12 × 15 ม. + ลานจอดรถหน้าร้าน",
       "พื้นที่ขาย 12.00 × 9.00 ม. ห้องเก็บสินค้า ห้องเย็น ห้องพนักงาน ห้องน้ำ ที่จอดรถหน้าร้าน · สูง 4.00 ม.",
       [grid(PARK, 0, 0, 3, 1, 4.0, 5.0) + grid(SHOP, 0, 5.0, 3, 2, 4.0, 4.5)
        + [(STORE, 0, 14.0, 6.0, 3.0), (OFFICE, 6.0, 14.0, 3.0, 3.0), (BATH, 9.0, 14.0, 3.0, 3.0)]],
       roof="mini3", style="modern", h=4.0, use="retail"),
    _d("BIZ-MART-3", "biz_store", "ร้านขายของชำ + บ้านพักชั้นบน 2 ชั้น",
       "ชั้นล่างร้านค้า 6.00 × 8.00 ม. ห้องเก็บของ ครัว ห้องน้ำ · ชั้นบนห้องนอน 2 ห้อง ห้องน้ำ · สูงชั้นละ 3.20 ม.",
       [grid(SHOP, 0, 0, 2, 1, 3.0, 5.0) + [(STORE, 0, 5.0, 2.5, 3.0), (STAIR, 2.5, 5.0, 1.5, 3.0),
                                           (KITCHEN, 4.0, 5.0, 2.0, 1.5), (BATH, 4.0, 6.5, 2.0, 1.5)],
        [(BED, 0, 0, 3.0, 3.0), (BED, 3.0, 0, 3.0, 3.0), (LIVING, 0, 3.0, 2.5, 5.0), (STAIR, 2.5, 5.0, 1.5, 3.0),
         (HALL, 2.5, 3.0, 3.5, 2.0), (BATH, 4.0, 5.0, 2.0, 3.0)]],
       roof="hip", style="general", h=3.2, use="shophouse",
       note="ชั้นบนเป็นที่พักอาศัย — น้ำหนักจรพื้นใช้ของร้านค้า (ตึกแถว ห้องแถว ส่วนพาณิชย์) ทั้งอาคาร"),
    _d("BIZ-MART-4", "biz_store", "ร้านสะดวกซื้อริมถนน หลังคาจั่ว + กันสาดหน้าร้าน",
       "พื้นที่ขาย 10.00 × 8.00 ม. ห้องเก็บสินค้า ห้องน้ำ ระเบียงหน้าร้าน 2.00 ม. · สูง 3.50 ม.",
       [[(PORCH, 0, 0, 10.0, 2.0)] + grid(SHOP, 0, 2.0, 2, 2, 5.0, 4.0)
        + [(STORE, 0, 10.0, 6.0, 3.0), (OFFICE, 6.0, 10.0, 2.0, 3.0), (BATH, 8.0, 10.0, 2.0, 3.0)]],
       roof="gable", style="general", h=3.5, use="retail"),
]

ENTRIES = [e for _c, e, _l in _ALL]
LAYOUTS = {c: L for c, _e, L in _ALL}
for _e in ENTRIES:                                   # the area of every storey, for the list
    _e["area"] = round(sum(r[3] * r[4] for f in LAYOUTS[_e["code"]]["floors"] for r in f), 1)
