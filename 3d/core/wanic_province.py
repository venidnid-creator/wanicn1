# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Material prices by province (ราคาวัสดุก่อสร้าง สำนักงานพาณิชย์จังหวัด).

The program carries no official prices: the Ministry of Commerce publishes
them every month for each province.  This module keeps one *price book* per
province on the user's computer, reads the commerce office's table (Excel
.xlsx, CSV, or rows copied from the web page), and matches its item names to
the materials the BOQ asks for.

Pure Python — no Qt — so it is tested on its own.
"""
from __future__ import annotations

import csv
import datetime
import difflib
import io
import json
import os
import re
import zipfile
from xml.etree import ElementTree as ET

#: The 77 provinces, by region (as the commerce ministry groups them).
REGIONS = {
    "กรุงเทพฯ และปริมณฑล": [
        "กรุงเทพมหานคร", "นนทบุรี", "ปทุมธานี", "สมุทรปราการ", "สมุทรสาคร",
        "นครปฐม"],
    "ภาคกลาง": [
        "พระนครศรีอยุธยา", "อ่างทอง", "ลพบุรี", "สิงห์บุรี", "ชัยนาท", "สระบุรี",
        "นครนายก", "สุพรรณบุรี", "กาญจนบุรี", "ราชบุรี", "เพชรบุรี",
        "ประจวบคีรีขันธ์", "สมุทรสงคราม"],
    "ภาคตะวันออก": [
        "ชลบุรี", "ระยอง", "จันทบุรี", "ตราด", "ฉะเชิงเทรา", "ปราจีนบุรี",
        "สระแก้ว"],
    "ภาคเหนือ": [
        "เชียงใหม่", "เชียงราย", "ลำปาง", "ลำพูน", "แม่ฮ่องสอน", "น่าน", "พะเยา",
        "แพร่", "อุตรดิตถ์", "ตาก", "สุโขทัย", "พิษณุโลก", "พิจิตร", "เพชรบูรณ์",
        "กำแพงเพชร", "นครสวรรค์", "อุทัยธานี"],
    "ภาคตะวันออกเฉียงเหนือ": [
        "นครราชสีมา", "บุรีรัมย์", "สุรินทร์", "ศรีสะเกษ", "อุบลราชธานี",
        "ยโสธร", "อำนาจเจริญ", "ชัยภูมิ", "ขอนแก่น", "อุดรธานี", "เลย",
        "หนองคาย", "บึงกาฬ", "หนองบัวลำภู", "มหาสารคาม", "ร้อยเอ็ด",
        "กาฬสินธุ์", "สกลนคร", "นครพนม", "มุกดาหาร"],
    "ภาคใต้": [
        "นครศรีธรรมราช", "กระบี่", "พังงา", "ภูเก็ต", "สุราษฎร์ธานี", "ระนอง",
        "ชุมพร", "สงขลา", "สตูล", "ตรัง", "พัทลุง", "ปัตตานี", "ยะลา",
        "นราธิวาส"],
}
PROVINCES = [p for ps in REGIONS.values() for p in ps]
assert len(PROVINCES) == len(set(PROVINCES)) == 77

#: จังหวัดที่มีพรมแดนติดกัน (ง4) — for the materials the province's office has no price of,
#: a neighbour's announced price fills the empty items only (with a note); symmetric
_BORDERS = {
    "กรุงเทพมหานคร": "นนทบุรี ปทุมธานี สมุทรปราการ สมุทรสาคร นครปฐม ฉะเชิงเทรา",
    "นนทบุรี": "ปทุมธานี นครปฐม พระนครศรีอยุธยา",
    "ปทุมธานี": "พระนครศรีอยุธยา สระบุรี นครนายก ฉะเชิงเทรา",
    "สมุทรปราการ": "ฉะเชิงเทรา",
    "สมุทรสาคร": "นครปฐม ราชบุรี สมุทรสงคราม",
    "นครปฐม": "พระนครศรีอยุธยา สุพรรณบุรี กาญจนบุรี ราชบุรี",
    "พระนครศรีอยุธยา": "สระบุรี ลพบุรี อ่างทอง สุพรรณบุรี",
    "อ่างทอง": "ลพบุรี สิงห์บุรี สุพรรณบุรี",
    "ลพบุรี": "สิงห์บุรี นครสวรรค์ เพชรบูรณ์ ชัยภูมิ นครราชสีมา สระบุรี",
    "สิงห์บุรี": "นครสวรรค์ ชัยนาท สุพรรณบุรี",
    "ชัยนาท": "นครสวรรค์ อุทัยธานี สุพรรณบุรี",
    "สระบุรี": "นครราชสีมา นครนายก",
    "นครนายก": "นครราชสีมา ปราจีนบุรี ฉะเชิงเทรา",
    "สุพรรณบุรี": "กาญจนบุรี อุทัยธานี",
    "กาญจนบุรี": "ตาก อุทัยธานี ราชบุรี",
    "ราชบุรี": "สมุทรสงคราม เพชรบุรี",
    "เพชรบุรี": "สมุทรสงคราม ประจวบคีรีขันธ์",
    "ประจวบคีรีขันธ์": "ชุมพร",
    "ชลบุรี": "ฉะเชิงเทรา ระยอง จันทบุรี",
    "ระยอง": "จันทบุรี",
    "จันทบุรี": "ฉะเชิงเทรา สระแก้ว ตราด",
    "ฉะเชิงเทรา": "ปราจีนบุรี สระแก้ว",
    "ปราจีนบุรี": "นครราชสีมา สระแก้ว",
    "สระแก้ว": "นครราชสีมา บุรีรัมย์",
    "เชียงใหม่": "แม่ฮ่องสอน เชียงราย ลำปาง ลำพูน ตาก",
    "เชียงราย": "พะเยา ลำปาง",
    "ลำปาง": "พะเยา แพร่ สุโขทัย ตาก ลำพูน",
    "ลำพูน": "ตาก",
    "แม่ฮ่องสอน": "ตาก",
    "น่าน": "พะเยา แพร่ อุตรดิตถ์",
    "พะเยา": "แพร่",
    "แพร่": "อุตรดิตถ์ สุโขทัย",
    "อุตรดิตถ์": "สุโขทัย พิษณุโลก เลย",
    "ตาก": "สุโขทัย กำแพงเพชร นครสวรรค์ อุทัยธานี",
    "สุโขทัย": "พิษณุโลก กำแพงเพชร",
    "พิษณุโลก": "เลย เพชรบูรณ์ พิจิตร กำแพงเพชร",
    "พิจิตร": "เพชรบูรณ์ นครสวรรค์ กำแพงเพชร",
    "เพชรบูรณ์": "เลย ขอนแก่น ชัยภูมิ นครสวรรค์",
    "กำแพงเพชร": "นครสวรรค์",
    "นครสวรรค์": "อุทัยธานี",
    "นครราชสีมา": "ชัยภูมิ ขอนแก่น บุรีรัมย์",
    "บุรีรัมย์": "ขอนแก่น มหาสารคาม สุรินทร์",
    "สุรินทร์": "มหาสารคาม ร้อยเอ็ด ศรีสะเกษ",
    "ศรีสะเกษ": "ร้อยเอ็ด ยโสธร อุบลราชธานี",
    "อุบลราชธานี": "ยโสธร อำนาจเจริญ",
    "ยโสธร": "ร้อยเอ็ด มุกดาหาร อำนาจเจริญ",
    "อำนาจเจริญ": "มุกดาหาร",
    "ชัยภูมิ": "ขอนแก่น",
    "ขอนแก่น": "อุดรธานี หนองบัวลำภู เลย มหาสารคาม กาฬสินธุ์",
    "อุดรธานี": "หนองคาย สกลนคร กาฬสินธุ์ หนองบัวลำภู เลย",
    "เลย": "หนองคาย หนองบัวลำภู",
    "หนองคาย": "บึงกาฬ",
    "บึงกาฬ": "นครพนม สกลนคร",
    "มหาสารคาม": "กาฬสินธุ์ ร้อยเอ็ด",
    "ร้อยเอ็ด": "กาฬสินธุ์ มุกดาหาร",
    "กาฬสินธุ์": "สกลนคร มุกดาหาร",
    "สกลนคร": "นครพนม มุกดาหาร",
    "นครพนม": "มุกดาหาร",
    "ชุมพร": "ระนอง สุราษฎร์ธานี",
    "ระนอง": "สุราษฎร์ธานี พังงา",
    "สุราษฎร์ธานี": "พังงา กระบี่ นครศรีธรรมราช",
    "พังงา": "กระบี่ ภูเก็ต",
    "กระบี่": "นครศรีธรรมราช ตรัง",
    "นครศรีธรรมราช": "ตรัง พัทลุง สงขลา",
    "ตรัง": "พัทลุง สตูล",
    "พัทลุง": "สตูล สงขลา",
    "สตูล": "สงขลา",
    "สงขลา": "ยะลา ปัตตานี",
    "ปัตตานี": "ยะลา นราธิวาส",
    "ยะลา": "นราธิวาส",
}
NEIGHBOURS: dict = {p: [] for p in PROVINCES}
for _a, _bs in _BORDERS.items():
    for _b in _bs.split():
        NEIGHBOURS[_a].append(_b)
        NEIGHBOURS[_b].append(_a)
NEIGHBOURS = {k: sorted(set(v), key=PROVINCES.index) for k, v in NEIGHBOURS.items()}


def find_in(text: str) -> str:
    """The province named in a free text («ต.โคกกลอย อ.ตะกั่วทุ่ง จ.พังงา», «กทม.») — '' when none."""
    t = str(text or "")
    if any(k in t for k in ("กรุงเทพ", "กทม")):
        return "กรุงเทพมหานคร"
    hits = [p for p in PROVINCES if p in t]
    # the longest name wins («นครปฐม» is not «นคร…» of another); the last written wins a tie (… จ.พังงา)
    return max(hits, key=lambda p: (len(p), t.rfind(p)), default="")


def site_of(data) -> str:
    """The province of the job for the loads (แผ่นดินไหว ลม): the one chosen for the prices, else the one
    written as the place of the drawings or of the calc book (owner, 10 Dec review: the drawings said
    «พังงา» but the calculation had no province, so the earthquake was never checked)."""
    d = data or {}
    p = find_in(d.get("province") or "")
    if p:
        return p
    for txt in ((d.get("drawing_info") or {}).get("location"), (d.get("calc") or {}).get("place"),
                ((d.get("takeoff") or {}).get("settings") or {}).get("location")):
        p = find_in(txt or "")
        if p:
            return p
    return ""


def distances(province: str) -> dict:
    """``{province: number of borders crossed}`` from ``province`` over the shared borders (NEIGHBOURS)."""
    out = {province: 0}
    todo = [province]
    while todo:
        nxt = []
        for p in todo:
            for q in NEIGHBOURS.get(p, []):
                if q not in out:
                    out[q] = out[p] + 1
                    nxt.append(q)
        todo = nxt
    return out


def by_distance(province: str) -> list:
    """Every other province, nearest first (borders crossed, then the list order); islands last."""
    d = distances(province)
    far = max(d.values() or [0]) + 1
    return sorted((p for p in PROVINCES if p != province), key=lambda p: (d.get(p, far), PROVINCES.index(p)))


#: ส่วนกลาง (ประกาศหลักเกณฑ์ราคากลาง 2569 ข้อ 9.9.2): the central price list serves these four
CENTRAL = frozenset({"กรุงเทพมหานคร", "นนทบุรี", "ปทุมธานี", "สมุทรปราการ"})


def neighbours(province: str) -> list:
    """The provinces bordering ``province`` (in the regions' order)."""
    return list(NEIGHBOURS.get(province, []))

#: Where the user reads the official prices (opened in the browser).
PRICE_SITE = ("https://index.tpso.go.th/construction-material-prices/"
              "prices-building-materials")


def market_search_url(item: str, province: str) -> str:
    """A web search for the item's shop price in the province."""
    from urllib.parse import quote_plus
    q = f"ราคา {item} {province} ร้านวัสดุก่อสร้าง"
    return "https://www.google.com/search?q=" + quote_plus(q)

#: MOC Open Data — average construction-material prices by province
#: (ราคาวัสดุก่อสร้าง สนค.), https://data.moc.go.th/OpenData/CSIProductIndexes
API = "https://dataapi.moc.go.th"

#: Province codes (มาตรฐานรหัสจังหวัด) the MOC API uses.
CODES = {
    "กรุงเทพมหานคร": "10", "สมุทรปราการ": "11", "นนทบุรี": "12",
    "ปทุมธานี": "13", "พระนครศรีอยุธยา": "14", "อ่างทอง": "15", "ลพบุรี": "16",
    "สิงห์บุรี": "17", "ชัยนาท": "18", "สระบุรี": "19", "ชลบุรี": "20",
    "ระยอง": "21", "จันทบุรี": "22", "ตราด": "23", "ฉะเชิงเทรา": "24",
    "ปราจีนบุรี": "25", "นครนายก": "26", "สระแก้ว": "27", "นครราชสีมา": "30",
    "บุรีรัมย์": "31", "สุรินทร์": "32", "ศรีสะเกษ": "33", "อุบลราชธานี": "34",
    "ยโสธร": "35", "ชัยภูมิ": "36", "อำนาจเจริญ": "37", "บึงกาฬ": "38",
    "หนองบัวลำภู": "39", "ขอนแก่น": "40", "อุดรธานี": "41", "เลย": "42",
    "หนองคาย": "43", "มหาสารคาม": "44", "ร้อยเอ็ด": "45", "กาฬสินธุ์": "46",
    "สกลนคร": "47", "นครพนม": "48", "มุกดาหาร": "49", "เชียงใหม่": "50",
    "ลำพูน": "51", "ลำปาง": "52", "อุตรดิตถ์": "53", "แพร่": "54", "น่าน": "55",
    "พะเยา": "56", "เชียงราย": "57", "แม่ฮ่องสอน": "58", "นครสวรรค์": "60",
    "อุทัยธานี": "61", "กำแพงเพชร": "62", "ตาก": "63", "สุโขทัย": "64",
    "พิษณุโลก": "65", "พิจิตร": "66", "เพชรบูรณ์": "67", "ราชบุรี": "70",
    "กาญจนบุรี": "71", "สุพรรณบุรี": "72", "นครปฐม": "73", "สมุทรสาคร": "74",
    "สมุทรสงคราม": "75", "เพชรบุรี": "76", "ประจวบคีรีขันธ์": "77",
    "นครศรีธรรมราช": "80", "กระบี่": "81", "พังงา": "82", "ภูเก็ต": "83",
    "สุราษฎร์ธานี": "84", "ระนอง": "85", "ชุมพร": "86", "สงขลา": "90",
    "สตูล": "91", "ตรัง": "92", "พัทลุง": "93", "ปัตตานี": "94", "ยะลา": "95",
    "นราธิวาส": "96",
}
assert sorted(CODES) == sorted(PROVINCES)

_TH_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.",
              "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def region_of(province: str) -> str:
    for r, ps in REGIONS.items():
        if province in ps:
            return r
    return ""


def month_label(year: int, month: int) -> str:
    """``(2026, 9)`` → ``ก.ย. 2569`` (a Buddhist-era year is kept)."""
    y = year + 543 if year < 2400 else year
    return f"{_TH_MONTHS[(month - 1) % 12]} {y}"


def last_month(today=None) -> str:
    """The month the rules say to use: the one before this (``ก.ย. 2569``)."""
    d = today or datetime.date.today()
    y, m = (d.year, d.month - 1) if d.month > 1 else (d.year - 1, 12)
    return f"{_TH_MONTHS[m - 1]} {y + 543}"


# ---------------------------------------------------------------------------
# Price books on disk
# ---------------------------------------------------------------------------

def book_dir() -> str:
    """``%APPDATA%\\WANICNSURVEY\\ราคาวัสดุ`` (or ``~/.local/share/…``)."""
    env = os.environ.get("WANIC_PRICE_DIR")
    if env:
        return env
    base = os.environ.get("APPDATA") or os.path.join(
        os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "WANICNSURVEY", "ราคาวัสดุ")


def _path(province: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]', "_", province)
    return os.path.join(book_dir(), f"{safe}.json")


def load_book(province: str) -> dict | None:
    try:
        with open(_path(province), encoding="utf-8") as fh:
            b = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(b, dict) or not isinstance(b.get("prices"), dict):
        return None
    return b


def save_book(province: str, prices: dict, month: str = "",
              source: str = "", src: dict | None = None,
              item: dict | None = None) -> dict:
    """Write the province's book; ``src`` says where each price came from
    (``พาณิชย์`` / ``กรอกเอง`` / ``ตัวอย่าง``)."""
    os.makedirs(book_dir(), exist_ok=True)
    book = {"province": province, "month": month,
            "source": source or f"สำนักงานพาณิชย์จังหวัด{province}",
            "updated": datetime.date.today().isoformat(),
            "prices": {k: float(v) for k, v in prices.items()
                       if _num(v) is not None and float(v) > 0
                       # สพฐ. prices belong to the สพฐ. job only, never to the
                       # province's book every other job reads (ง6)
                       and (src or {}).get(k) not in ("สพฐ.", "ข้างเคียง")}}
    book["src"] = {k: (src or {}).get(k, "พาณิชย์") for k in book["prices"]}
    book["item"] = {k: v for k, v in (item or {}).items() if k in book["prices"]}
    with open(_path(province), "w", encoding="utf-8") as fh:
        json.dump(book, fh, ensure_ascii=False, indent=1)
    return book


def books() -> list[str]:
    """Provinces that have a saved price book."""
    return [p for p in PROVINCES if os.path.exists(_path(p))]


# ---------------------------------------------------------------------------
# Reading the commerce office's table
# ---------------------------------------------------------------------------

def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip().replace(",", "").replace("฿", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return float(s)


_UNITS = ("ลบ.ม.", "ตร.ม.", "ตร.ฟ.", "ลบ.ฟ.", "กก.", "ตัน", "ก้อน", "แผ่น",
          "ถุง", "เส้น", "ท่อน", "ต้น", "ม.", "เมตร", "ชุด", "ลิตร", "แกลลอน",
          "ถัง", "อัน", "ตัว", "บาน", "ม้วน", "คิว", "โหล", "กล่อง", "ลูก")


def _is_unit(s: str) -> bool:
    s = s.strip()
    return bool(s) and len(s) <= 10 and any(s.startswith(u) or s == u
                                             for u in _UNITS)


_FULL_MONTHS = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม",
                "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม",
                "พฤศจิกายน", "ธันวาคม"]


def _header(cells):
    """Column indices of a header row (``รายการ`` … ``หน่วย`` …), or None."""
    name = next((i for i, c in enumerate(cells)
                 if re.fullmatch(r"(ชื่อ)?รายการ(สินค้า|วัสดุ)?", c)), None)
    if name is None:
        return None
    unit = next((i for i, c in enumerate(cells) if c.startswith("หน่วย")),
                None)
    return {"name": name, "unit": unit}


def detect_month(rows) -> str:
    """``ก.ย. 2569`` from a table's title or header (``ระยะเวลา กันยายน
    2569`` / a ``กันยายน`` column with ``2569`` elsewhere), or ""."""
    month = year = None
    for row in rows[:40]:
        for c in row:
            c = str(c or "")
            for mi, name in enumerate(_FULL_MONTHS):
                if name in c:
                    m = re.search(name + r"\s*(25\d\d)", c)
                    if m:
                        return f"{_TH_MONTHS[mi]} {m.group(1)}"
                    month = month if month is not None else mi
            y = re.search(r"\b(25[5-9]\d)\b", c)
            if y and year is None:
                year = y.group(1)
    if month is not None and year:
        return f"{_TH_MONTHS[month]} {year}"
    return ""


def parse_rows(rows) -> list[tuple[str, str, float]]:
    """``[(name, unit, price)]`` from table rows.

    With a header row (``รหัสหมวด · ชื่อหมวดสินค้า · รหัส · รายการ · หน่วย ·
    กันยายน`` as the commerce ministry's table has) the columns are taken
    from it.  Without one, the name is the text just before the unit (or the
    longest text) and the price the last number after the name — a row with
    last month's and this month's prices gives this month."""
    out = []
    head = None
    for row in rows:
        cells = [re.sub(r"\s+", " ", str(c if c is not None else "")).strip()
                 for c in row]
        h = _header(cells)
        if h:
            head = h
            continue
        nums = [(i, _num(c)) for i, c in enumerate(cells)]
        nums = [(i, n) for i, n in nums if n is not None]
        if not nums:
            continue
        if head and head["name"] < len(cells):
            ni, name = head["name"], cells[head["name"]]
            u = head["unit"]
            unit = cells[u] if u is not None and u < len(cells) else ""
        else:
            texts = [(i, c) for i, c in enumerate(cells)
                     if c and _num(c) is None]
            ui = next((i for i, c in texts if _is_unit(c)), None)
            unit = cells[ui] if ui is not None else ""
            names = [(i, c) for i, c in texts if not _is_unit(c)]
            if not names:
                continue
            before = [t for t in names if ui is not None and t[0] < ui]
            ni, name = before[-1] if before else max(names,
                                                      key=lambda t: len(t[1]))
        after = [n for i, n in nums if i > ni]
        if not after and head:
            continue
        price = (after or [nums[-1][1]])[-1]
        if price <= 0 or len(name) < 2 or _num(name) is not None:
            continue
        out.append((name, unit, price))
    return out


def rows_from_text(text: str) -> list[list[str]]:
    """Rows of pasted text (tabs from a web page / Excel) or CSV; a cell
    wrapped over two lines in quotes stays one cell."""
    text = text.lstrip("\ufeff")
    delim = "\t" if "\t" in text else ","
    return [r for r in csv.reader(io.StringIO(text), delimiter=delim)
            if any(c.strip() for c in r)]


def rows_from_xlsx(data: bytes) -> list[list[str]]:
    """Every sheet's rows of an .xlsx file (no extra library needed)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    z = zipfile.ZipFile(io.BytesIO(data))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter(
                f"{{{ns['m']}}}t")))
    rows = []
    sheets = sorted(n for n in z.namelist()
                    if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    for name in sheets:
        root = ET.fromstring(z.read(name))
        for r in root.iter(f"{{{ns['m']}}}row"):
            cells = {}
            for c in r.findall("m:c", ns):
                ref = c.get("r", "")
                col = 0
                for ch in re.match(r"[A-Z]*", ref).group(0):
                    col = col * 26 + ord(ch) - 64
                t = c.get("t")
                v = c.find("m:v", ns)
                if t == "s" and v is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(
                        f"{{{ns['m']}}}t"))
                else:
                    val = v.text if v is not None else ""
                cells[col - 1 if col else len(cells)] = val
            if cells:
                rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def read_file(path: str) -> list[tuple[str, str, float]]:
    return read_table(path)[0]


def read_table(path: str) -> tuple[list, str]:
    """``(items, month)`` of a price file (.xlsx / .csv / text)."""
    rows = _file_rows(path)
    return parse_rows(rows), detect_month(rows)


#: Thai marks above / below the line (a PDF's text may put them a letter late)
_MARKS = re.compile("[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]")


def _strip(s: str) -> str:
    return _MARKS.sub("", str(s or "")).replace("ำ", "า")


#: a unit read with its marks out of place → the unit (only where that is not ambiguous:
#: ตัน and ต้น read alike, so neither is guessed)
def _mark_key(s: str) -> tuple:
    """(the letters, the marks) — the same for a word whose marks sit a letter late."""
    s = str(s or "").replace("ำ", "\u0e4dา")
    return _MARKS.sub("", s).rstrip("."), "".join(sorted(_MARKS.findall(s)))


_UNIT_FIX = {}
for _u0 in _UNITS + ("ตารางเมตร", "ลูกบาศก์เมตร", "กิโลกรัม", "ขวด", "กระป๋อง", "ลัง", "ขด"):
    _UNIT_FIX.setdefault(_mark_key(_u0), []).append(_u0)
_UNIT_FIX = {k: v[0] for k, v in _UNIT_FIX.items() if len(v) == 1}


def _unit_token(tok: str):
    """The unit a token is (its marks put back in place), or None."""
    if _is_unit(tok):
        return tok
    return _UNIT_FIX.get(_mark_key(tok))


def rows_from_lines(lines) -> list:
    """Rows of a list read line by line (a PDF): «name … unit price [price]» → [name, unit, prices…]."""
    rows = []
    for ln in lines:
        t = str(ln).split()
        for i in range(1, len(t) - 1):
            u = _unit_token(t[i])
            if u and _num(t[i + 1]) is not None:
                name = t[:i]
                if len(name) > 1 and re.fullmatch(r"[A-Z]{0,2}\d[\d.\-]*", name[0]):
                    name = name[1:]                 # the list's own item code
                rows.append([" ".join(name), u] + t[i + 1:])
                break
        else:
            if t:
                rows.append([" ".join(t)])
    return rows


def rows_from_pdf(path: str) -> list:
    """The PDF's lines as rows (QtPdf — nothing to install)."""
    from core import wanic_obec as O
    return rows_from_lines(O.read_pdf(path).splitlines())


def rows_from_docx(data: bytes) -> list:
    """The rows of every table of a Word file (.docx), and its other
    paragraphs line by line."""
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml"))

    def text(el):
        return "".join(t.text or "" for t in el.iter(w + "t")).strip()
    rows, in_table = [], set()
    for tbl in root.iter(w + "tbl"):
        for tr in tbl.iter(w + "tr"):
            cells = [text(tc) for tc in tr.findall(w + "tc")]
            if any(cells):
                rows.append(cells)
        for p_ in tbl.iter(w + "p"):
            in_table.add(id(p_))
    lines = [text(p_) for p_ in root.iter(w + "p") if id(p_) not in in_table]
    return rows + rows_from_lines([x for x in lines if x])


def _file_rows(path: str) -> list:
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] == b"PK":
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        if "word/document.xml" in names:
            return rows_from_docx(data)
        return rows_from_xlsx(data)
    if data[:5] == b"%PDF-":
        try:
            rows = rows_from_pdf(path)
        except ValueError:
            raise ValueError("เปิดไฟล์ PDF ไม่ได้ — ใช้ไฟล์ Excel หรือคัดลอกตารางจากหน้าเว็บมาวาง") from None
        if not any(len(r) > 1 for r in rows):
            raise ValueError("ไม่พบตารางราคาในไฟล์ PDF นี้ (อาจเป็นภาพสแกน) — ใช้ไฟล์ Excel หรือคัดลอกตารางมาวาง")
        return rows
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("ไฟล์ .xls / .doc รุ่นเก่า — เปิดแล้วบันทึกเป็น .xlsx / .docx หรือ CSV ก่อน "
                         "หรือคัดลอกตารางมาวาง")
    for enc in ("utf-8-sig", "cp874", "tis-620"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = data.decode("utf-8", "replace")
    return rows_from_text(text)


# ---------------------------------------------------------------------------
# Matching the commerce office's names to the BOQ's material keys
# ---------------------------------------------------------------------------

def _norm(s: str) -> str:
    s = s.lower().replace("×", "x").replace("”", '"').replace("“", '"')
    s = re.sub(r"[()\[\]{},;:•\-–—/]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _bar(name: str):
    """``RB6`` / ``DB16`` from a commerce-office rebar name, or None."""
    n = _norm(name)
    m = re.fullmatch(r"(rb|db)\s*(\d{1,2})", n)
    if m:
        return f"{m.group(1).upper()}{int(m.group(2))}"
    if "เหล็ก" not in n or not re.search(
            r"เส้น|เสริม|sr|sd|rb|db|ข้ออ้อย|กลม", n):
        return None
    if re.search(r"ตะแกรง|wire|รูปพรรณ|กล่อง|แผ่น|ฉาก|ท่อ", n):
        return None
    m = re.search(r"(\d{1,2})\s*(?:มม|mm)", n)
    if not m:
        return None
    d = int(m.group(1))
    deformed = bool(re.search(r"ข้ออ้อย|sd|\bdb", n))
    return f"{'DB' if deformed else 'RB'}{d}"


# Unit conversion: the commerce office's unit → the BOQ's unit.
_SAME = [{"ม.", "เมตร", "ม"}, {"ตร.ม.", "ตารางเมตร", "ตร.ม"},
         {"ลบ.ม.", "ลูกบาศก์เมตร", "คิว", "ลบ.ม"}, {"ตร.ฟ.", "ตร.ฟุต", "ตารางฟุต"},
         {"ลบ.ฟ.", "ลบ.ฟุต", "ลูกบาศก์ฟุต"}, {"กก.", "กิโลกรัม", "กก"},
         {"ต้น"}, {"แผ่น"}, {"ก้อน"}, {"ลิตร"}, {"ท่อน"},
         # one counted piece: สนค. prices a switch, a lamp, a meter, a tank as «อัน», «ดวง», «เครื่อง», «ใบ»
         # where the BOQ counts the same thing as «ชุด» (owner 25 Dec: the price lists of every province)
         {"ชุด", "อัน", "ตัว", "ชิ้น", "ดวง", "เครื่อง", "ใบ"}, {"บาน"}, {"เส้น"}, {"ถุง"}]


def _u(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).strip()


#: how far a matched price may stand from the rough figure of its key before it is taken for a wrong row or a
#: wrong unit (a brick priced per thousand read per piece …) — the row is left, the key stays unpriced
PLAUSIBLE = 5.0


def plausible(key: str, price: float) -> bool:
    """``price`` within ×/÷ PLAUSIBLE of the key's rough figure (wanic_std2569.SAMPLE_PRICES); a key with no
    rough figure is always plausible."""
    try:
        from core import wanic_std2569 as S
        ref = float(S.SAMPLE_PRICES.get(key) or 0.0)
    except Exception:                                  # noqa: BLE001
        ref = 0.0
    if ref <= 0 or price <= 0:
        return True
    return ref / PLAUSIBLE <= price <= ref * PLAUSIBLE


def unit_factor(name: str, unit: str, target: str):
    """Multiply the commerce price by this to get the price per ``target``
    (``ตัน``→``กก.`` 1/1000, a 50 kg bag → 1/50, 100 bricks a bag → 1/100,
    ตร.ฟ.→ตร.ม. 10.764 …); None when it cannot be converted safely."""
    u, t = _u(unit), _u(target)
    if not t or not u:
        return 1.0
    for grp in _SAME:
        g = {_u(x) for x in grp}
        if u in g and t in g:
            return 1.0
    if t == "กก.":
        if u == "ตัน":
            return 0.001
        m = (re.search(r"บรรจุ\s*([\d.]+)\s*กก", name) or
             re.search(r"(?:นน\.?|น้ำหนัก)\s*(?:สุทธิ)?\s*([\d.]+)\s*กก", name) or
             re.search(r"([\d.]+)\s*ก\.?\s*ก\.?\s*/\s*(?:ถุง|ถงุ|ลัง|กระสอบ)", name))
        if m and u in ("ถุง", "ลัง", "กระสอบ", "ท่อน", "ม้วน", "ถัง", "เส้น"):
            return 1.0 / float(m.group(1))
        # a steel sheet «หนา 6 มม. ขนาด 4' x 8' หนัก 140 กก./แผ่น» (owner 31 Dec, Phuket's list): per kg from its weight
        m = re.search(r"หนัก\s*([\d.]+)\s*กก\.?\s*/\s*(แผ่น|ท่อน|เส้น)", name)
        if m and u in ("แผ่น", "ท่อน", "เส้น") and float(m.group(1)) > 0:
            return 1.0 / float(m.group(1))
        m = re.search(r"น้ำหนักต่อขด\s*([\d.]+)\s*-\s*([\d.]+)\s*กก", name)
        if m and u in ("ม้วน", "ขด"):
            return 2.0 / (float(m.group(1)) + float(m.group(2)))
    if t in ("ม.", "เมตร") and u in ("ท่อน", "ม้วน", "เส้น", "ขด"):
        # a pipe of 4 m, a 100 m coil of wire (สนค. «ยาว 4 เมตร», «ยาว 100 เมตร») → per metre
        m = re.search(r"ยาว\s*([\d.]+)\s*(?:เมตร|ม\.)", name)
        if m and float(m.group(1)) > 0:
            return 1.0 / float(m.group(1))
    if t == "ก้อน":
        m = re.search(r"(\d+)\s*ก้อน\s*/", unit + " " + name)
        if m:
            return 1.0 / float(m.group(1))
        # a price «ต่อ 1,000 ก้อน» / «พันก้อน» / «100 ก้อน» (review 28 Dec: a wall at 1,120 บาท/ตร.ม.)
        m = re.search(r"([\d,]+)\s*ก้อน", u)
        if m and float(m.group(1).replace(",", "")) > 1:
            return 1.0 / float(m.group(1).replace(",", ""))
        if re.search(r"^(พัน|1พัน)ก้อน", u):
            return 1.0 / 1000
        if re.search(r"^ร้อยก้อน", u):
            return 1.0 / 100
    if t == "ตร.ม." and u in ("ตร.ฟ.", "ตร.ฟุต"):
        return 10.7639
    if t == "ตร.ฟ." and u == "ตร.ม.":
        return 1 / 10.7639
    if t == "ลิตร":
        m = re.search(r"([\d.]+)\s*ลิตร", name)
        if m and u in ("ถัง", "กระป๋อง", "แกลลอน", "ขวด"):
            return 1.0 / float(m.group(1))
        if u == "แกลลอน":
            return 1 / 3.785
    if t == "ตร.ม." and u == "กล่อง":
        m = re.search(r"(\d+)\s*แผ่น\s*/\s*กล่อง", name)
        z = re.search(r"(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*(ซม|นิ้ว|\"|”)?",
                      name)
        if m and z:
            a, b = float(z.group(1)), float(z.group(2))
            cm = z.group(3) == "ซม" or max(a, b) > 24
            area = a * b * (1e-4 if cm else 0.00064516)
            return 1.0 / (area * float(m.group(1)))
    return None


#: key pattern → (commerce-name pattern, preferred pattern). The first row
#: of the province table that fits (the preferred one if any) is used.
_RULES = [
    (r"^ทรายหยาบ", r"^ทรายหยาบ", None),
    (r"^ทรายละเอียด", r"^ทรายละเอียด", None),
    (r"^ทรายถม", r"^ทรายถม", None),
    (r"^หิน(เบอร์|ย่อย)|^หิน\s*1", r"^หิน(ย่อย|\s*เบอร์|\s*1|ก่อสร้าง)",
     r"เบอร์\s*1|1\s*-\s*2"),
    (r"silica", r"^ปูนซีเมนต์.*(ซิลิ|silica)|^ปูนซีเมนต์ผสม", r"ซิลิ|silica"),
    (r"^ปูนซีเมนต์ปอร์ตแลนด์", r"^ปูนซีเมนต์(ปอร์ตแลนด์|ไฮดรอลิก)",
     r"ประเภท\s*1|มอก\.?\s*15"),
    (r"^ปูนซีเมนต์ผสม", r"^ปูนซีเมนต์ผสม", r"มอก\.?\s*80"),
    (r"^คอนกรีต.*ผสมเสร็จ", None, None),                     # by strength
    (r"^ลวดผูก", r"^ลวดผูกเหล็ก", None),
    (r"^ตะปู", r"^ตะปูตอกไม้", r"(^|\D)3\s*(นิ้ว|\")"),
    (r"ไม้อัด", r"^(แผ่น)?ไม้อัด(?!ซีเมนต์)", r"20\s*มม|2(\.0)?\s*ซม|เบอร์\s*20"),
    (r"^ไม้ยาง", r"^ไม้ยาง", r"(1\s*1/2|1½)\s*\"?\s*x\s*3"),
    (r"ยูคาลิปตัส|ไม้ค้ำยัน", r"ยูคาลิปตัส", r"3\s*นิ้ว\s*ยาว\s*3"),
    (r"^อิฐมอญ|อิฐก่อสร้างสามัญ", r"^อิฐ(มอญ|ก่อสร้างสามัญ).*7\s*x\s*16\s*x\s*3\.5", None),
    (r"^กระจกใส.*5", r"^กระจกใส.*(^|\D)5\s*มม", None),
    (r"^ปูนกาว", r"^ปูนกาว", None),
    (r"ยาแนว", r"^(ปูน)?ยาแนว", None),
    (r"^น้ำยาผสมปูน", r"^น้ำยาผสมปูน", None),
    (r"^กระเบื้องคอนกรีต", r"^กระเบื้องคอนกรีตมุงหลังคา", None),
    (r"^ครอบสันโค้ง", r"^ครอบสันโค้ง.*(คอนกรีต|ซีแพค|cpac)", None),
    (r"^เหล็กแผ่นดำ(\s*\(|\s+เพลท)", r"^เหล็กแผ่น(ดำ|เรียบ)", None),
    (r"^เหล็กกล่อง(\s*\(|\s+ทั่วไป)", r"^เหล็ก(กล่อง|แป๊บ(เหลี่ยม|สี่เหลี่ยม))", None),
    (r"^เหล็กรูปพรรณ", r"^เหล็ก(ตัวซี|รางน้ำ|ฉาก)",
     r"100\s*x\s*50\s*x\s*20.*3\.2|3\.2.*100\s*x\s*50"),
    (r"^กระเบื้อง.*เซรามิ.*12", r"^กระเบื้อง.*(เซรามิ|ปูพื้น).*(12\s*x\s*12|30\s*x\s*30)",
     None),
    (r"^กระเบื้อง.*เซรามิ.*8", r"^กระเบื้อง.*(เซรามิ|ปูพื้น).*(8\s*x\s*8|20\s*x\s*20)",
     None),
]


def _strength(s: str):
    # the cube strength «280 กก./ตร.ซม.» first — «มอก. 213-2560» in สนค.'s names is not a strength
    m = re.search(r"(\d{3})\s*กก\.?\s*/?\s*ตร\.?\s*ซม", s) or re.search(r"ผสมเสร็จ\D*?(\d{3})", s)
    return m.group(1) if m else None


def match(items, keys, units=None, cutoff: float = 0.8) -> dict:
    """``{key: (price per the key's unit, source_name)}``.

    Each BOQ key looks for its rows in the province table — rebar by size
    and grade, ready-mixed concrete by strength, the rest by the rules above
    (a preferred brand/size first), and lastly the same name — and only a
    row whose unit converts to the key's unit (``units[key]``) is used."""
    units = units or {}
    rows = [(str(n), str(u or ""), float(p), _norm(str(n)))
            for n, u, p in items if _num(p) is not None and float(p) > 0]
    out: dict = {}

    def take(key, cands, prefer=None):
        # ประกาศหลักเกณฑ์ราคากลาง 2569 ข้อ 9.2.1 / 9.3.1: an item announced at more than one price takes the
        # lowest — among the rows of the size/grade the BOQ asks for (``prefer``) when there are any
        ok = []
        for n, u, p, nn in cands:
            f = unit_factor(n, u, units.get(key, ""))
            if f is not None and plausible(key, p * f):
                ok.append((round(p * f, 4), n, bool(prefer and re.search(prefer, nn))))
        if not ok:
            return False
        pool = [r for r in ok if r[2]] or ok
        best = min(pool, key=lambda r: r[0])
        out[key] = (best[0], best[1])
        return True

    for key in dict.fromkeys(keys):
        found = candidates(key, rows, cutoff)
        if found:
            take(key, *found)
    for key, (p, name) in list(out.items()):       # a stronger grade put in its place: said on the line
        a, b = _strength(_norm(key)), _strength(_norm(name))
        ca, cb = re.search(r"ชั้น\s*([\d.]+)", key), re.search(r"ชั้น\s*([\d.]+)", name)
        if "ผสมเสร็จ" in key and a and b and b > a:
            out[key] = (p, f"ปรับเป็นคอนกรีต {b} กก./ตร.ซม. (สูงกว่าแบบ {a} — บัญชีไม่มี {a}): {name}")
        elif ca and cb and float(cb.group(1)) != float(ca.group(1)):
            hi = "สูงกว่า" if float(cb.group(1)) > float(ca.group(1)) else "ต่ำกว่า"
            out[key] = (p, f"ปรับเป็นท่อชั้น {cb.group(1)} ({hi}แบบ ชั้น {ca.group(1)} — บัญชีไม่มี): {name}")
    # a PDF's text may hold the Thai marks a letter late: what is still missing is looked
    # for again with the marks left out of both sides (the units stay as they are)
    loose = [(n, u, p, re.sub(r"(?<=[\u0e00-\u0e7f])\s+(?=[\u0e00-\u0e7f])", "", _strip(nn)))
             for n, u, p, nn in rows]
    for key in dict.fromkeys(keys):
        if key not in out:
            found = candidates(key, loose, cutoff, loose=True)
            if found:
                take(key, *found)
    return out


def candidates(key: str, rows, cutoff: float = 0.8, loose: bool = False):
    """``(rows, preferred-pattern)`` that may price ``key``; ``rows`` are
    ``(name, unit, price, normalised name)``.  None when no rule applies.
    ``loose``: the names without their Thai marks (and the rules too)."""
    if loose:
        S_ = _strip
        rules = [(S_(a), S_(b) if b else b, S_(c) if c else c) for a, b, c in _RULES]
    else:
        def S_(x):
            return x
        rules = _RULES
    nk = S_(_norm(key))
    bar = _bar(key)
    if bar:
        return [r for r in rows if _bar(r[0]) == bar], r"sd\.?\s*40|sr\.?\s*24"
    sized = _sized(re.sub(r"\s+", " ", str(key).lower()))        # sizes as written: «3/4"» is not «3 4»
    if sized and not loose:
        hits = [r for r in rows if re.search(sized[0], re.sub(r"\s+", " ", r[0].lower()))]
        if hits:
            return hits, sized[1]
        # owner 31 Dec «วัสดุที่ไม่เข้ากัน … ให้ปรับได้เลย จะได้มีราคาตรงกับพาณิชย์»: a PVC class the list lacks →
        # another class it has
        c = re.search(r"ชั้น\\s\*([\d\\.]+)\\b", sized[0])
        if c:
            want = float(c.group(1).replace("\\", ""))
            # owner 31 Dec «วัสดุอื่น ๆ เปลี่ยนได้หมดตามพาณิชย์จังหวัด ยกเว้นวัสดุที่ใช้ในโครงสร้างอาคาร»: a pipe is not
            # structure — a stronger class first, else the nearest weaker one the list has (said on the line)
            for up in sorted((5.0, 8.5, 13.5), key=lambda x: (x < want, abs(x - want))):
                if up == want:
                    continue
                pat = sized[0].replace(c.group(0), rf"ชั้น\s*{re.escape(f'{up:g}')}\b")
                hits = [r for r in rows if re.search(pat, re.sub(r"\s+", " ", r[0].lower()))]
                if hits:
                    return hits, sized[1]
    rule = next((r for r in rules if re.search(r[0], nk)), None)
    if rule:
        if rule[1] is None:                        # ready-mixed by strength
            st = _strength(nk)
            mixed = [r for r in rows if r[3].startswith(S_("คอนกรีต")) and S_("ผสมเสร็จ") in r[3]]
            same = [r for r in mixed if _strength(r[3]) == st]
            if same or not st:
                return same, None
            # owner 31 Dec: the strength the list lacks → the nearest stronger one it has (240 → 280), never weaker —
            # concrete is structure («รายการคำนวณโครงสร้างยังต้องรับแรงได้เหมือนเดิม»): the calc stays at the design
            # strength, the stronger concrete only adds margin
            up = sorted({_strength(r[3]) for r in mixed if (_strength(r[3]) or 0) > st})
            return ([r for r in mixed if _strength(r[3]) == up[0]] if up else []), None
        return [r for r in rows if re.search(rule[1], r[3])], rule[2]
    same = [r for r in rows if r[3] == nk]
    if same:
        return same, None
    # the cheap upper bounds first (same result as ratio() alone, ~100× faster on ส่วนกลาง's 5,000+ rows)
    scored = []
    sm = difflib.SequenceMatcher(None, "", nk)
    for r in rows:
        if 2.0 * min(len(r[3]), len(nk)) / ((len(r[3]) + len(nk)) or 1) < cutoff:
            continue
        sm.set_seq1(r[3])
        if sm.quick_ratio() < cutoff:
            continue
        q = sm.ratio()
        if q >= cutoff:
            scored.append((q, r))
    if scored:
        return [max(scored, key=lambda t: t[0])[1]], None
    return None


_INCH = {"½": "1/2", "¾": "3/4", "¼": "1/4"}


def _sized(nk: str):
    """(row pattern, preferred) for the materials named by a size the BOQ writes otherwise than สนค.:
    PVC pipe by class and diameter, THW wire by its cross-section, wall switches and outlets."""
    m = re.search(r"^ท่อ\s*(?:ลงน้ำ\s*)?(?:pvc|พีวีซี)\D*?(\d+\s+\d/\d|\d/\d|[½¾¼]|\d+)\s*(?:\"|นิ้ว)", nk)
    if m:
        dia = _INCH.get(m.group(1), m.group(1))
        dia = re.escape(dia).replace(r"\ ", r"\s*")
        c = re.search(r"ชั้น\s*([\d.]+)", nk)
        cls = re.escape(c.group(1)) if c else r"(8\.5|13\.5)"
        return (rf"^ท่อ\s*(?:pvc|พีวีซี).*ชั้น\s*{cls}\b.*(ศูนย์กลาง|ศก\.?)\s*{dia}\s*(\"|นิ้ว)", None)
    m = re.search(r"^สาย\s*(?:ไฟฟ้า\s*)?thw\s*([\d.]+)\s*ตร\.?\s*มม", nk)
    if m:                                       # «4 ตร.มม.» is สนค.'s «1 x 4.0 ตร.มม.»
        n = m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1)
        return (rf"thw.*1\s*x\s*{re.escape(n)}(?:\.0+)?\s*ตร", None)
    if re.search(r"^ก๊อกสนาม\s*(½|1/2)", nk):
        return (r"^ก๊อก.*สนาม.*1/2\s*(\"|นิ้ว)", None)
    if re.search(r"^มาตรวัดน้ำ\s*(½|1/2)", nk):
        return (r"^มาตรวัดน้ำ.*(1/2\s*(\"|นิ้ว)|\b15\s*มม)", None)
    m = re.search(r"^ท่อ\s*emt\s*(1/2|3/4|1)\s*(\"|นิ้ว)", nk)
    if m:
        return (rf"emt.*\D{re.escape(m.group(1))}\s*(\"|นิ้ว)", None)
    m = re.search(r"ดาวน์ไลท์\s*(\d+)\s*w\b", nk)
    if m:
        return (rf"ดาวน์ไลท์.*\D{m.group(1)}\s*วัตต์", None)
    if re.search(r"^เบรกเกอร์ลูกย่อย", nk):
        return (r"^เบรกเกอร์\s*ขนาด\s*\d+\s*a\b", r"\b20\s*a\b")
    m = re.search(r"^ตะแกรงเหล็ก.*?ø\s*([\d.]+)\s*มม.*?@\s*([\d.]+)\s*ม", nk)
    if m:
        d_, s_ = (re.escape(m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1)),
                  re.escape(m.group(2)))
        return (rf"^ตะแกรงเหล็ก.*ศก\.?\s*{d_}(?:\.0+)?\s*มม.*{s_}\s*x\s*{s_}", None)
    m = re.search(r"^ถังบำบัด.*?([\d,]+)\s*ลิตร", nk)
    if m:
        return (rf"^ถังบำบัด.*(?<![\d,]){re.escape(m.group(1))}\s*ลิตร", None)
    if re.search(r"^สวิตช์ทางเดียว", nk):
        return (r"^สวิตช์ไฟฟ้าทางเดียว", None)
    if re.search(r"^เต้ารับคู่.*(กราวด์|3\s*ขา)", nk):
        return (r"^เต้ารับคู่.*(กราวด์|3\s*ขา|มีกราวด์)", None)
    return None


def coverage(prices: dict, need) -> tuple[int, list[str]]:
    """How many of the needed keys are priced, and the missing ones."""
    need = list(need)
    missing = [k for k in need if not (_num(prices.get(k)) or 0) > 0]
    return len(need) - len(missing), missing


# ---------------------------------------------------------------------------
# Online: MOC Open Data API (run on the user's computer)
# ---------------------------------------------------------------------------

class FetchError(Exception):
    pass


def _records(payload):
    if isinstance(payload, dict):
        for k in ("data", "result", "results", "items", "records"):
            if isinstance(payload.get(k), list):
                return payload[k]
        return []
    return payload if isinstance(payload, list) else []


def _field(rec, *names):
    for n in names:
        if n in rec and rec[n] not in (None, ""):
            return rec[n]
    low = {str(k).lower(): v for k, v in rec.items()}
    for n in names:
        if low.get(n.lower()) not in (None, ""):
            return low[n.lower()]
    return None


def latest_items(records) -> tuple[list, str]:
    """``([(name, unit, price)], "ก.ย. 2569")`` — each item's newest price."""
    best: dict = {}
    for rec in _records(records):
        if not isinstance(rec, dict):
            continue
        name = _field(rec, "com_name_th", "commodity_name_th", "com_name",
                      "product_name", "name_th", "name")
        price = _num(_field(rec, "price", "price_value", "avg_price", "value"))
        if not name or price is None or price <= 0:
            continue
        y = int(_num(_field(rec, "year", "yr")) or 0)
        m = int(_num(_field(rec, "month", "mn")) or 0)
        unit = str(_field(rec, "units", "unit", "unit_th") or "")
        code = str(_field(rec, "com_code", "code") or name)
        if code not in best or (y, m) > best[code][0]:
            best[code] = ((y, m), (re.sub(r"\s+", " ", str(name)).strip(),
                                   unit, price))
    if not best:
        return [], ""
    ym = max(v[0] for v in best.values())
    items = [v[1] for v in best.values()]
    return items, (month_label(*ym) if ym[0] else "")


def parse_month(label: str):
    """``ก.ย. 2569`` / ``กันยายน 2569`` → ``(2026, 9)`` (None if unreadable)."""
    label = str(label or "")
    y = re.search(r"(25\d\d|20\d\d)", label)
    for names in (_TH_MONTHS, _FULL_MONTHS):
        for mi, n in enumerate(names):
            if n in label and y:
                yr = int(y.group(1))
                return (yr - 543 if yr > 2400 else yr, mi + 1)
    return None


def _default_opener(url, timeout):
    import urllib.request
    req = urllib.request.Request(url, headers={
        "User-Agent": "WANICNSURVEY", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_online(province: str, keys=None, units=None, target=None,
                 today=None, opener=None, timeout: float = 45.0,
                 progress=None, workers: int = 6, years_back: int = 2):
    """The province's announced prices for the BOQ materials, from the MOC
    Open Data API, one small request per product code.

    For each material the newest month **on or before** ``target``
    (``(year, month)``, default last month) that the province announced is
    used — September not announced yet → August → July … back to the year
    before.  Returns ``(items, month, url)`` where ``items`` are
    ``(name, unit, price)`` (the name ends in ``[ราคา ส.ค. 2569]`` when an
    older month had to be used) and ``month`` the newest month found.

    ``opener(url, timeout)`` → bytes is for tests; ``progress(text)``
    reports; ``WANIC_OFFLINE`` turns the network off."""
    import concurrent.futures as cf
    import threading
    from core.wanic_moc_codes import CODES as MOC
    if os.environ.get("WANIC_OFFLINE"):
        raise FetchError("ปิดการเชื่อมต่อออนไลน์ไว้ (WANIC_OFFLINE)")
    pcode = CODES.get(province)
    if not pcode:
        raise FetchError(f"ไม่รู้จักรหัสจังหวัด «{province}»")
    opener = opener or _default_opener
    say = progress or (lambda _t: None)
    d = today or datetime.date.today()
    if target is None:
        target = parse_month(last_month(d))
    units = units or {}
    rows = [(n, u, 1.0, _norm(n), c) for c, n, u in MOC]
    keys = list(dict.fromkeys(keys or []))
    plan = []                                        # (key, [codes])
    for k in keys:
        f = candidates(k, rows, 0.95)
        if not f:
            continue
        cands, pref = f
        cands = [r for r in cands
                 if unit_factor(r[0], r[1], units.get(k, "")) is not None]
        cands.sort(key=lambda r: 0 if pref and re.search(pref, r[3]) else 1)
        if cands:
            plan.append((k, cands[:4]))
    if not plan:
        raise FetchError("ไม่มีรายการวัสดุที่ค้นจากรหัสสินค้าพาณิชย์ได้")
    cache: dict = {}
    lock = threading.Lock()
    state = {"path": None, "ok": 0, "errors": [], "done": 0, "url": ""}
    paths = ["csi-product-indexes", "csi-indexes"]

    def year_records(code, year):
        ck = (code, year)
        with lock:
            if ck in cache:
                return cache[ck]
        recs = None
        for path in ([state["path"]] if state["path"] else paths):
            url = (f"{API}/{path}?province_code={pcode}&com_code={code}"
                   f"&from_year={year}&to_year={year}")
            try:
                recs = _records(json.loads(opener(url, timeout)
                                           .decode("utf-8-sig")))
            except Exception as e:                      # noqa: BLE001
                with lock:
                    if len(state["errors"]) < 6:
                        state["errors"].append(f"{path}: {e}")
                continue
            with lock:
                state["path"], state["ok"], state["url"] = \
                    path, state["ok"] + 1, url
            break
        with lock:
            cache[ck] = recs or []
        return recs or []

    def newest(recs):
        best = None
        for rec in recs if isinstance(recs, list) else []:
            if not isinstance(rec, dict):
                continue
            price = _num(_field(rec, "price", "price_value", "avg_price",
                                "value"))
            y = int(_num(_field(rec, "year", "yr")) or 0)
            m = int(_num(_field(rec, "month", "mn")) or 0)
            if not price or price <= 0 or not y or (y, m) > tuple(target):
                continue
            if best is None or (y, m) > best[0]:
                best = ((y, m), price, rec)
        return best

    def one(task):
        key, cands = task
        for n, u, _p, _nn, code in cands:
            for y in range(target[0], target[0] - years_back, -1):
                hit = newest(year_records(code, y))
                if hit:
                    (yy, mm), price, rec = hit
                    name = str(_field(rec, "com_name_th", "commodity_name_th",
                                      "com_name", "name") or n)
                    unit = str(_field(rec, "units", "unit") or u)
                    return key, (re.sub(r"\s+", " ", name).strip(), unit,
                                 price, (yy, mm))
        with lock:
            state["done"] += 1
        return key, None

    found = []
    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = [ex.submit(one, t) for t in plan]
        for i, fut in enumerate(cf.as_completed(futs), 1):
            say(f"กำลังขอราคาจังหวัด{province} ({i}/{len(plan)} รายการ)")
            _k, hit = fut.result()
            if hit:
                found.append(hit)
    if not found:
        if not state["ok"]:
            raise FetchError("ดึงราคาจากกระทรวงพาณิชย์ไม่สำเร็จ — " +
                             "; ".join(state["errors"][:3]))
        raise FetchError(f"จังหวัด{province}ยังไม่มีราคาประกาศถึงเดือน "
                         f"{month_label(*target)} (ย้อนหลัง {years_back} ปี)")
    newest_ym = max(h[3] for h in found)
    items = []
    seen = set()
    for name, unit, price, ym in found:
        if (name, unit) in seen:
            continue
        seen.add((name, unit))
        if ym != newest_ym:
            name = f"{name} [ราคา {month_label(*ym)}]"
        items.append((name, unit, price))
    return items, month_label(*newest_ym), state["url"]


# ---------------------------------------------------------------------------
# สนค. (index.tpso.go.th) — the whole province's construction-material price list in one request
# (owner 22 Dec «หาไม่มีในราคาพาณิชย์จังหวัด ให้โปรแกรมหาราคาวัสดุในจังหวัดมาใส่ได้เลย โดยแจ้งแหล่งที่มา»)
# ---------------------------------------------------------------------------

#: กองดัชนีเศรษฐกิจการค้า สนค. กระทรวงพาณิชย์ — ราคาวัสดุก่อสร้างรายจังหวัด (the site the price page shows)
TPSO = "https://index.tpso.go.th"
TPSO_SOURCE = "ราคาวัสดุก่อสร้าง สำนักงานนโยบายและยุทธศาสตร์การค้า (สนค.) กระทรวงพาณิชย์ index.tpso.go.th"


class _TpsoHttp:
    """GET/POST JSON to the สนค. site with its cookie and CSRF token (as the site's own page does)."""

    def __init__(self, timeout: float = 45.0):
        import http.cookiejar
        import urllib.request
        self.timeout = timeout
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.token = None
        self.cache: dict = {}

    def __call__(self, path: str, body=None):
        import urllib.request
        if body is None and path in self.cache:                     # the province list (master) once a search
            return self.cache[path]
        if body is not None and self.token is None:
            self.token = (self("/api/csrf-token") or {}).get("csrfToken") or ""
        head = {"User-Agent": "WANICNSURVEY", "Accept": "application/json", "Content-Type": "application/json"}
        if body is not None:
            head["x-csrf-token"] = self.token
        req = urllib.request.Request(TPSO + path, headers=head, method="GET" if body is None else "POST",
                                     data=None if body is None else json.dumps(body).encode("utf-8"))
        with self.op.open(req, timeout=self.timeout) as r:
            out = json.loads(r.read().decode("utf-8-sig"))
        if body is None:
            self.cache[path] = out
        return out


def tpso_latest(province: str, http=None):
    """``(year CE, month)`` of the newest list สนค. has for ``province`` (None when it has none)."""
    code = CODES.get(province)
    http = http or _TpsoHttp()
    for t in (http("/api/cmip/master") or {}).get("types") or []:
        if str(t.get("type")) == code and t.get("latestYear"):
            y = int(t["latestYear"])
            return (y - 543 if y > 2400 else y, int(t.get("latestMonth") or 12))
    return None


def tpso_items(province: str, year: int, month: int, http=None, search: str = "") -> list:
    """The province's list for one month: ``[(name, unit, price, code)]`` (empty when not announced)."""
    code = CODES.get(province)
    if not code:
        raise FetchError(f"ไม่รู้จักรหัสจังหวัด «{province}»")
    http = http or _TpsoHttp()
    be = year + 543 if year < 2400 else year
    body = {"YearBase": 2558, "Categories": [], "Search": search, "Types": [code], "HeadCategories": [],
            "TimeOption": True, "Period": {"StartYear": be, "StartMonth": month, "EndYear": be, "EndMonth": month}}
    out = []
    for rec in http("/api/cmip/filter", body) or []:
        price = None
        for y in rec.get("years") or []:
            for m in y.get("months") or []:
                if _num(m.get("priceCur")):
                    price = _num(m.get("priceCur"))
        if price and price > 0:
            out.append((re.sub(r"\s+", " ", str(rec.get("commodityNameTH") or "")).strip(),
                        str(rec.get("unitName") or "").strip(), float(price), str(rec.get("commodityCode") or "")))
    return out


def fetch_tpso(province: str, target=None, http=None, back: int = 12, progress=None):
    """The province's newest announced list on or before ``target`` ``(year, month)`` from สนค.:
    ``(items [(name, unit, price)], month label, source text)``."""
    say = progress or (lambda _t: None)
    if os.environ.get("WANIC_OFFLINE"):
        raise FetchError("ปิดการเชื่อมต่อออนไลน์ไว้ (WANIC_OFFLINE)")
    if province not in CODES:
        raise FetchError(f"ไม่รู้จักรหัสจังหวัด «{province}»")
    http = http or _TpsoHttp()
    try:
        say(f"ขอรายการราคาจังหวัด{province} จาก สนค. …")
        latest = tpso_latest(province, http)
        if latest is None:
            raise FetchError(f"สนค. ยังไม่มีราคาวัสดุก่อสร้างของจังหวัด{province}")
        y, m = latest
        if target and tuple(target) < (y, m):
            y, m = target
        for _i in range(max(1, back)):
            items = tpso_items(province, y, m, http)
            if items:
                lab = month_label(y, m)
                return ([(n, u, p) for n, u, p, _c in items], lab,
                        f"{TPSO_SOURCE} — จังหวัด{province} เดือน {lab}")
            y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    except FetchError:
        raise
    except Exception as e:                                          # noqa: BLE001 -- network
        raise FetchError(f"เชื่อมต่อ สนค. ไม่สำเร็จ — {e}") from e
    raise FetchError(f"จังหวัด{province}ยังไม่มีราคาประกาศใน {back} เดือนที่ผ่านมา (สนค.)")


def search_missing(province: str, keys, units=None, have=None, target=None, http=None, progress=None,
                   fetch=None) -> dict:
    """ค้นหาราคาที่ขาด: for every key without a price in ``have``, the price from สนค. — the province
    first, then its neighbouring provinces, then ส่วนกลาง (กรุงเทพมหานคร) — each with where it came from.
    Returns ``{key: (price, item name, where, src, province)}`` with src «พาณิชย์» / «ข้างเคียง» / «ส่วนกลาง».
    No price is made up: a key no list carries stays missing."""
    have = dict(have or {})
    http = http or (None if fetch else _TpsoHttp())
    fetch = fetch or (lambda p: fetch_tpso(p, target, http, progress=progress))
    want = [k for k in dict.fromkeys(keys or []) if not float(have.get(k) or 0) > 0]
    out: dict = {}
    hops = distances(province)
    # ประกาศคณะกรรมการราคากลาง (หลักเกณฑ์และวิธีการกำหนดราคากลางงานก่อสร้าง 2569) ข้อ 9:
    #  9.2 ส่วนกลาง (กรุงเทพฯ นนทบุรี ปทุมธานี สมุทรปราการ): the สนค. list; 9.3 ภูมิภาค: the province's office —
    #  then the bordering provinces, the LOWEST of them (9.2.2 / 9.3.2); past those the estimator surveys the
    #  price and records it (9.2.3 / 9.3.3): what is found further away is only a reference, marked so
    central = province in CENTRAL
    first = ("กรุงเทพมหานคร", "ส่วนกลาง") if central else (province, "พาณิชย์")
    near = []
    for p_ in ([province] if not central else sorted(CENTRAL)):
        for nb in neighbours(p_):
            nb = "กรุงเทพมหานคร" if nb in CENTRAL else nb          # a central neighbour: the central list
            if nb not in near and nb != province and nb != first[0]:
                near.append(nb)
    tier3 = [(p_, "จังหวัดอื่น") for p_ in REGIONS.get(region_of(province), [])
             if p_ not in near and p_ != province and p_ not in CENTRAL]
    if not central and "กรุงเทพมหานคร" not in near:
        tier3.append(("กรุงเทพมหานคร", "ส่วนกลาง"))
    seen = {first[0], *near, *(p_ for p_, _s in tier3)}
    tier3 += [(p_, "จังหวัดอื่น") for p_ in by_distance(province) if p_ not in seen]
    got: dict = {}

    def take(prov):
        try:
            return prov, fetch(prov)
        except FetchError as e:
            return prov, e

    def note(prov, src, lab):
        where = (f"สนค. จังหวัด{prov} เดือน {lab}" if prov != "กรุงเทพมหานคร"
                 else f"สนค. ราคาส่วนกลาง (กรุงเทพมหานคร) เดือน {lab}")
        if src == "จังหวัดอื่น":
            where += f" (จังหวัดอื่น ห่าง {hops.get(prov, 0)} จังหวัด)"
        return where

    def priced(prov):
        res = got[prov] if prov in got else take(prov)[1]
        got[prov] = res
        return None if (res is None or isinstance(res, FetchError)) else res

    # 1) the province's own list (or the central list)
    res = priced(first[0])
    if res:
        items, lab, _s = res
        for k, (price, name) in match(items, want, units).items():
            out[k] = (float(price), name, note(first[0], first[1], lab), first[1], first[0])
    # 2) the bordering provinces: every one asked, the lowest kept
    want = [k for k in want if k not in out]
    if want and near:
        if progress:
            progress(f"ค้นราคาที่ขาด {len(want)} รายการ ในจังหวัดข้างเคียง {len(near)} จังหวัด (ใช้ราคาต่ำสุด) …")
        best: dict = {}
        for prov in near:
            res = priced(prov)
            if not res:
                continue
            items, lab, _s = res
            for k, (price, name) in match(items, want, units).items():
                if k not in best or float(price) < best[k][0]:
                    best[k] = (float(price), name, note(prov, "ข้างเคียง", lab) + " — ต่ำสุดของจังหวัดข้างเคียง (ข้อ 9.3.2)",
                               "ข้างเคียง", prov)
        out.update(best)
    # 3) further away: a reference only — the rules ask for a price survey with its record
    want = [k for k in want if k not in out]
    if want and tier3:
        far = [p_ for p_, s_ in tier3 if s_ == "จังหวัดอื่น" and p_ not in got]
        if far:
            from concurrent.futures import ThreadPoolExecutor
            if progress:
                progress(f"ค้นราคาที่ยังขาด {len(want)} รายการ ในจังหวัดอื่นอีก {len(far)} จังหวัด …")
            with ThreadPoolExecutor(6) as ex:
                got.update(dict(ex.map(take, far)))
        for prov, src in tier3:
            want = [k for k in want if k not in out]
            if not want:
                break
            res = priced(prov)
            if not res:
                continue
            items, lab, _s = res
            for k, (price, name) in match(items, want, units).items():
                out[k] = (float(price), name, note(prov, src, lab)
                          + " — ราคาอ้างอิง: ข้อ 9.3.3 ให้สืบราคาในท้องที่และจัดทำบันทึกการสืบราคา", src, prov)
    return out


# ---- the calc book's site (review 30 Dec) ----------------------------------------------------------------------

def stamp_book_site(data) -> dict:
    """Remember the province and the roof wind the calc book was printed with (``data["book_site"]``), so the
    drawings and the BOQ printed later can say when they no longer match it."""
    from core import wanic_calc as C
    st = {"site": site_of(data), "wind": float(C.basis(data or {}).get("wind") or 0.0)}
    (data if data is not None else {})["book_site"] = st
    return st


def book_site_warning(data) -> str:
    """The warning when the job's province (or the wind it gives) is not the one the calc book used — '' when it
    matches or no book was printed yet."""
    st = (data or {}).get("book_site") or {}
    if not st:
        return ""
    from core import wanic_calc as C
    now, wind = site_of(data), float(C.basis(data or {}).get("wind") or 0.0)
    if now == st.get("site") and abs(wind - float(st.get("wind") or 0.0)) < 1e-6:
        return ""
    was = st.get("site") or "ไม่ได้เลือกจังหวัด"
    return (f"รายการคำนวณที่พิมพ์ไว้ใช้ {was} (ลม {float(st.get('wind') or 0):g} กก./ตร.ม.) แต่งานนี้เป็น "
            f"{now or 'ไม่ได้เลือกจังหวัด'} (ลม {wind:g} กก./ตร.ม.) — ขนาดชิ้นส่วนในแบบและ BOQ จะไม่ตรงกับเล่มเดิม "
            "ต้องพิมพ์รายการคำนวณใหม่")
