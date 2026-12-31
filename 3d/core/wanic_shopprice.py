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


def apply_found(d: dict, found: dict, keys=None) -> int:
    """«นำราคาไปใช้ในโครงการนี้» (owner 31 Dec): the prices :func:`core.wanic_province.search_missing` found —
    ``{key: (price, item name, where, src, province)}`` — into the project ``d`` with their source on the line
    (the BOQ's remark): only the keys still without a price (and in ``keys`` when given). Returns how many."""
    for f in ("prices", "price_src", "price_note", "price_item"):
        d[f] = dict(d.get(f) or {})
    n = 0
    for k, (price, name, where, how, prov) in (found or {}).items():
        if keys is not None and k not in keys:
            continue
        if float(d["prices"].get(k) or 0) > 0 or not float(price or 0) > 0:
            continue
        d["prices"][k] = float(price)
        d["price_src"][k] = how
        d["price_item"][k] = (f"จ.{prov}: {name}" if how in ("ข้างเคียง", "จังหวัดอื่น") else name)
        d["price_note"][k] = where
        n += 1
    return n


# ---- อัตโนมัติจากร้านที่อนุญาตให้โปรแกรมอ่าน (owner 31 Dec «ต้องหาวิธีให้ครบ จากร้านค้าภายในจังหวัด หรือจังหวัดข้างเคียง») -----
#: boonthavorn.com's robots.txt allows every page («User-agent: * Allow: /») and its storefront answers product searches
#: openly (Magento GraphQL, no sign-in). HomePro and Global House forbid their search pages to programs in robots.txt
#: and ThaiWatsadu is behind a bot wall — those stay with the browser (above).
BT_GRAPHQL = "https://www.boonthavorn.com/graphql"
BT_NAME = "บุญถาวร"


def _bt_opener(url, data, timeout):
    import urllib.request
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                          "User-Agent": "WANICNSURVEY price check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def bt_search(q: str, opener=None, size: int = 12, timeout: float = 25.0) -> list:
    """[(name, price THB, sku, url)] of boonthavorn.com's products for ``q`` (cheapest first)."""
    import json
    import os
    if os.environ.get("WANIC_OFFLINE") and opener is None:
        return []
    body = json.dumps({"query": "{products(search:%s,pageSize:%d){items{name sku url_key "
                                "price_range{minimum_price{final_price{value}}}}}}" % (json.dumps(q), size)})
    raw = None
    for attempt in range(3):                              # the shop drops a request now and then: ask again
        try:
            raw = (opener or _bt_opener)(BT_GRAPHQL, body.encode("utf-8"), timeout)
            break
        except Exception:                                  # noqa: BLE001
            if attempt == 2:
                raise
            import time
            time.sleep(1.0 + attempt)
    items = (((json.loads(raw.decode("utf-8")) or {}).get("data") or {}).get("products") or {}).get("items") or []
    out = []
    for it in items:
        try:
            v = float(it["price_range"]["minimum_price"]["final_price"]["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if v > 0:
            out.append((str(it.get("name") or "").strip(), v, str(it.get("sku") or ""),
                        f"https://www.boonthavorn.com/{it.get('url_key')}.html" if it.get("url_key") else ""))
    return sorted(out, key=lambda r: r[1])


_PIECE = {"ชุด", "ใบ", "อัน", "บาน", "ชิ้น", "เครื่อง", "จุด", "ดวง", "ป้าย", "บ่อ", "คู่"}


def _core_words(q: str) -> list:
    """The words a product's name must hold: the query's Thai/alpha words, the sizes kept."""
    import re
    ws = [w for w in re.split(r"[\s,/()+×x]+", q) if len(w) >= 2 and not re.fullmatch(r"\d+(\.\d+)?", w)]
    return ws[:3]


#: (BOQ key pattern, the shop search words, words the product name must hold) — the short names the shop's search
#: finds for the BOQ's long descriptions; the product still has to carry the item's own words (no look-alikes)
SHOP_TERMS = [
    (r"^โถส้วมนั่งราบ", "สุขภัณฑ์", ["สุขภัณฑ์"]),
    (r"^สายชำระ", "สายฉีดชำระ", ["ชำระ"]),
    (r"^ที่ใส่กระดาษชำระ", "ที่ใส่กระดาษชำระ", ["กระดาษ"]),
    (r"^อ่างล้างหน้า", "อ่างล้างหน้า", ["อ่างล้างหน้า"]),
    (r"^กระจกเงา", "กระจกเงา", ["กระจก"]),
    (r"^สต๊อปวาล์ว", "สต๊อปวาล์ว", ["วาล์ว"]),
    (r"^ฟลอร์เดรน", "ฟลอร์เดรน", ["ฟลอร์เดรน"]),
    (r"^ตะแกรงกรองผง", "ตะแกรงกันกลิ่น", ["ตะแกรง"]),
    (r"^ถังบำบัด", "ถังบำบัดน้ำเสีย 600", ["บำบัด", "600"]),
    (r"^บ่อดักไขมัน", "ถังดักไขมัน 30", ["ไขมัน", "30"]),
    (r"^โคมไฟติดผนังภายนอก", "โคมไฟติดผนังภายนอก LED", ["โคม", "ผนัง"]),
    (r"^เต้ารับ LAN", "เต้ารับคอมพิวเตอร์ CAT6", ["CAT6"]),
    (r"^ตู้คอนซูมเมอร์", "ตู้คอนซูมเมอร์", ["คอนซูมเมอร์"]),
    (r"^หลักดิน", "หลักดิน 5/8", ["หลักดิน"]),
    (r"^เครื่องปรับอากาศติดผนัง 9,000", "แอร์ติดผนัง 9000 BTU", ["9"]),
    (r"^เครื่องปรับอากาศติดผนัง 12,000", "แอร์ติดผนัง 12000 BTU", ["12"]),
    (r"^พัดลมระบายอากาศ", "พัดลมระบายอากาศ 8", ["พัดลม"]),
    (r"^กล่องพักสาย 4x4", "กล่องพักสาย 4x4", ["4x4"]),
    (r"^กล่องแปดเหลี่ยม", "กล่องแปดเหลี่ยม", ["แปดเหลี่ยม"]),
    (r"^บ็อกลอย 2x4", "บ็อกลอย 2x4", ["2x4"]),
    (r"^กิ๊บจับท่อ EMT", "แคล้มป์ก้ามปู 1/2", ["1/2"]),
    (r"^คอนเนคเตอร์ EMT", "คอนเนคเตอร์ EMT 1/2", ["คอนเนค"]),
    (r"^ปูนกาวซีเมนต์", "กาวซีเมนต์ ปูกระเบื้อง", ["กาว"]),
    (r"^ปูนยาแนว", "ยาแนว", ["ยาแนว"]),
    (r"^น้ำยาผสมปูนก่อ", "น้ำยาผสมปูนก่อ", ["ผสม"]),
    (r"^น้ำยาผสมปูนฉาบ", "น้ำยาผสมปูนฉาบ", ["ผสม"]),
    (r"^สาย RG6", "สายนำสัญญาณ RG6", ["RG6"]),
    (r"^สาย UTP CAT6", "สายแลน CAT6", ["CAT6"]),
    (r"^กันซึมพื้นห้องน้ำ", "ซีเมนต์กันซึม", ["กันซึม"]),
    (r"^ตะปูเกลียว", "สกรู", ["สกรู"]),
]

#: words of an accessory or a spare part: a product named so is not the item unless the item says it
ACCESSORY = ("แป้น", "ครอบ", "อะไหล่", "ฝาปิด", "ขายึด", "ชุดซ่อม", "ข้อต่อ", "สติ๊กเกอร์", "สายอ่อน", "หัวฉีด")


def pieces_in(name: str):
    """How many pieces a pack holds when its name says «22ตัว» / «(10 ชิ้น)» / «แพ็ค 4» — else 1."""
    import re
    m = re.search(r"(\d+)\s*(ตัว|ชิ้น|อัน|ดอก|เม็ด)(?!\s*/)", name) or re.search(r"แพ็[คก]\s*(\d+)", name)
    n = int(m.group(1)) if m else 1
    return n if 1 < n <= 1000 else 1


def shop_terms(key: str) -> list:
    """[(search words, must-have words)] for ``key``: its row in SHOP_TERMS, then the plain query."""
    import re
    out = [(q, must) for pat, q, must in SHOP_TERMS if re.search(pat, key)]
    q = query(key)
    return out + [(q, _core_words(q)[:2])]


def shop_auto(keys, units, home: str, opener=None, day=None) -> dict:
    """{key: (price per BOQ unit, product, where, "ร้านค้า", province)} for the keys the shop sells in a unit the BOQ
    can take: one piece for a BOQ unit of pieces, else the pack size the product's name states (25 กก./ถุง, ยาว 4 ม.,
    10 แผ่น/กล่อง …); the cheapest product whose name holds the item's own words. Nothing is guessed: a product
    whose unit cannot be read from its name is left for the browser survey."""
    day = day or _dt.date.today()
    stamp = f"{day.day} {P._TH_MONTHS[day.month - 1]} {day.year + 543}"
    out = {}
    for k in keys:
        bu = str(units.get(k) or "")
        cands = []
        for q, words in shop_terms(k):
            try:
                found = bt_search(q, opener)
            except Exception:                              # noqa: BLE001 — the shop did not answer: next words
                continue
            cands = [r for r in found if not words or all(w.lower() in r[0].lower() for w in words)]
            if cands:
                break
        for name, price, sku, url in cands:
            if any(a in name and a not in k for a in ACCESSORY):
                continue                                   # a cover plate is not the valve
            if bu in _PIECE or bu in ("ตัว", "ดอก"):
                per = price / pieces_in(name)
            else:
                f = P.unit_factor(name, "กล่อง" if "กล่อง" in name else "ถุง" if "ถุง" in name else "ม้วน"
                                  if "ม้วน" in name else "ท่อน", bu)
                if f is None or f in (1.0,) and bu not in _PIECE:
                    continue
                per = price * f
            if not P.plausible(k, per):
                continue
            where = (f"{BT_NAME} (boonthavorn.com) ราคาหน้าเว็บ {stamp}: {name} รหัส {sku} ฿{price:,.2f}"
                     + (f" {url}" if url else "") + f" — ราคาออนไลน์ไม่แยกสาขา ตรวจรุ่น/สเปกตามแบบก่อนใช้")
            out[k] = (round(per, 2), name, where, SRC, home)
            break
    return out
