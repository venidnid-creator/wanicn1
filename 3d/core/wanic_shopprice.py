"""สืบราคาร้านค้า (กึ่งอัตโนมัติ) — owner 25 Dec:

«รายการวัสดุไหนไม่มี ให้ค้นหา จาก แหล่งขายในจังหวัดที่เลือก เช่น โฮมโปร ร้านขายวัสดุก่อสร้าง อื่น ๆ ตามเว็บ
ที่อยู่ในจังหวัดก่อน หากไม่มี ค่อย สืบจากจังหวัดข้างเคียง และร้านค้าในจังหวัดข้างเคียง โดยให้แจ้งแหล่งที่มาด้วย»
+ «ทำแบบกึ่งอัตโนมัติ».

The shops' sites do not allow programs to read their prices (403, signed requests, robots.txt), so the
program opens each shop's search page in the user's own browser with the material already typed in; the
user picks the branch, reads the price and types it here. The program then turns the shop's unit into the
BOQ's unit (from the pack size the user confirms) and writes the source on the line: the shop, the branch,
the province, the date and the link. Nothing is guessed: no price and no pack size is made up.
"""

from __future__ import annotations

import datetime as _dt
import re
from urllib.parse import quote, quote_plus

from core import wanic_province as P

#: (name, search address with ``{q}``) — the big building-material chains with branches across the country,
#: then a web search for the shops of the province itself.
SHOPS = [
    ("โฮมโปร", "https://www.homepro.co.th/search?q={q}"),
    ("ไทวัสดุ", "https://www.thaiwatsadu.com/th/search/{q}"),
    ("โกลบอลเฮ้าส์", "https://globalhouse.co.th/search?keyword={q}"),
    ("ดูโฮม", "https://www.dohome.co.th/search?q={q}"),
    ("บุญถาวร", "https://www.boonthavorn.com/catalogsearch/result/?q={q}"),
]
LOCAL = "ร้านวัสดุก่อสร้างในจังหวัด (ค้นหาเว็บ)"
SRC = "ร้านค้า"

#: words of a BOQ key that are not in a shop's product name
_DROP = [r"\(ต่อ\s*[^)]*\)", r"\(วัสดุ[^)]*\)", r"\(รวม[^)]*\)", r"\(พร้อม[^)]*\)", r"\(มาตรฐาน\)",
         r"\(มอก\.[^)]*\)", r"\(ม\.\)", r"\(เหมา[^)]*\)", r"\(ชุดอลูมิเนียม\)", r"\(ลูกบาศก์\)"]


def query(key: str) -> str:
    """The words to type into a shop's search box for a BOQ material key."""
    q = str(key)
    for pat in _DROP:
        q = re.sub(pat, " ", q)
    q = re.sub(r"^[A-Z]{1,2}\d+\s+", "", q)                     # «D1 ประตู…», «W14 …» → the item itself
    q = q.replace("×", "x").replace("Ø", "").replace("½", "1/2").replace("¾", "3/4")
    q = re.sub(r"\s*—\s*", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def search_url(shop: str, q: str, province: str = "") -> str:
    """The shop's search page for ``q`` (LOCAL: a web search for the province's shops)."""
    if shop == LOCAL:
        return P.market_search_url(q, province)
    for name, tpl in SHOPS:
        if name == shop:
            return tpl.format(q=quote(q) if "/search/" in tpl else quote_plus(q))
    raise KeyError(shop)


def places(province: str) -> list:
    """``[(province, label)]`` — where to look, in the owner's order: the province itself, its neighbours,
    then every other province nearest first."""
    if not province:
        return []
    d = P.distances(province)
    out = [(province, f"{province} (จังหวัดที่ก่อสร้าง)")]
    for p in P.by_distance(province):
        h = d.get(p)
        out.append((p, f"{p} (ข้างเคียง)" if h == 1 else f"{p} (ห่าง {h} จังหวัด)" if h else p))
    return out


def pack_amount(name: str, shop_unit: str, boq_unit: str):
    """How many BOQ units one shop unit holds, when the names say it (a 25 กก. bag → 25 กก., a 3.785 ลิตร
    gallon, a 4 m length …); None when only the user can say (a bag of sand in ลบ.ม.)."""
    f = P.unit_factor(name, shop_unit, boq_unit)
    if f is None or f <= 0:
        return None
    return round(1.0 / f, 6)


def per_unit(shop_price: float, amount: float) -> float:
    """Price per BOQ unit from the shop's price and the BOQ units in one shop unit."""
    if not (shop_price > 0 and amount > 0):
        raise ValueError("ต้องมีราคาและปริมาณต่อหน่วยขายมากกว่า 0")
    return round(shop_price / amount, 4)


def note(shop: str, branch: str, province: str, home: str, product: str, shop_price: float, shop_unit: str,
         amount: float, boq_unit: str, url: str = "", day=None) -> str:
    """The line's source as the BOQ prints it."""
    day = day or _dt.date.today()
    where = f"{shop}" + (f" สาขา{branch}" if branch else "") + f" จ.{province}"
    if province != home:
        where += " (ไม่พบในจังหวัดที่ก่อสร้าง)"
    txt = (f"{where}: {product} ฿{shop_price:,.2f}/{shop_unit}"
           + (f" = {amount:g} {boq_unit}" if shop_unit != boq_unit or abs(amount - 1) > 1e-9 else "")
           + f" สืบเมื่อ {day.day} {P._TH_MONTHS[day.month - 1]} {day.year + 543}")
    return txt + (f" {url}" if url else "")


def record(d: dict, key: str, shop: str, branch: str, province: str, product: str, shop_price: float,
           shop_unit: str, amount: float, boq_unit: str, url: str = "", day=None) -> float:
    """Write the shop price of ``key`` into the project data ``d`` (prices, source, note); returns the price
    per BOQ unit."""
    price = per_unit(float(shop_price), float(amount))
    home = str(d.get("province") or province)
    for f in ("prices", "price_src", "price_note", "price_item"):
        d[f] = dict(d.get(f) or {})
    d["prices"][key] = price
    d["price_src"][key] = SRC
    d["price_note"][key] = note(shop, branch, province, home, product, float(shop_price), shop_unit,
                                float(amount), boq_unit, url, day)
    d["price_item"][key] = f"จ.{province}: {product}"
    return price


def todo(d: dict, need) -> list:
    """The needed materials still without a price, in the BOQ's order."""
    have = d.get("prices") or {}
    return [k for k in need if not float(have.get(k) or 0) > 0]
