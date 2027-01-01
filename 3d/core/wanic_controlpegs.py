# SPDX-License-Identifier: GPL-3.0-or-later
"""หมุดหลักฐานแผนที่ของจังหวัด (N E Z) — the control pegs a survey ties to, kept per province from the lists the user
imports (owner 1 Jan «ทำได้เลย 7»: the program reads and uses the values; the values themselves come from the owner's
files — the Department of Lands' and RTSD's lists, a province's notice, a CSV or Excel of the office — since their
sites do not serve a program). Each import keeps its source and date; a newer list of the same province updates the
pegs it names and keeps the rest (the owner's rule: a newer set is used, as an update while the older is not
cancelled); ``due`` says when the list is old enough to look for a newer one."""
from __future__ import annotations

import csv
import datetime as _dt
import io
import json
import math
import os
import re
from pathlib import Path

REMIND_MONTHS = 12                         # a list older than this: look for a newer issue
_TH = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def _file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "share")
    return Path(base) / "WANICNSURVEY" / "control_pegs.json"


def _load() -> dict:
    p = _file()
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    p = _file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _num(s: str):
    try:
        return float(str(s).translate(_TH).replace(",", "").replace(" ", ""))
    except ValueError:
        return None


def parse_rows(rows) -> list:
    """Pegs from table rows (lists of cells): a header names the columns (ชื่อ/หมุด/Name, N/เหนือ/Northing,
    E/ตะวันออก/Easting, Z/ระดับ/Elev, โซน/Zone, พื้นหลักฐาน/Datum); without a header each row is read as a name
    and numbers — the one between 600,000 and 2,300,000 is N, the one between 100,000 and 900,000 is E, a third
    under 3,000 is Z. [{"name", "E", "N", "Z", "zone", "datum"}]."""
    out, cols = [], None
    keys = {"name": ("ชื่อ", "หมุด", "name", "station", "point", "หมายเลข"), "N": ("n", "เหนือ", "north", "y"),
            "E": ("e", "ตะวันออก", "east", "x"), "Z": ("z", "ระดับ", "elev", "height", "h", "msl"),
            "zone": ("โซน", "zone"), "datum": ("พื้นหลักฐาน", "datum")}
    for r in rows:
        cells = [str(c or "").strip() for c in r]
        if not any(cells):
            continue
        if cols is None and sum(_num(c) is not None for c in cells) <= 1:
            low = [c.lower() for c in cells]
            got = {}
            for k, words in keys.items():
                for i, c in enumerate(low):
                    if i in got.values():
                        continue
                    if any(c == w or c.startswith(w + " ") or c.startswith(w + "(") or (len(w) > 2 and w in c) for w in words):
                        got[k] = i
                        break
            if "N" in got and "E" in got:
                cols = got
            continue
        p = {"zone": None, "datum": ""}
        if cols:
            p["name"] = cells[cols["name"]] if "name" in cols and cols["name"] < len(cells) else ""
            for k in ("E", "N", "Z"):
                p[k] = _num(cells[cols[k]]) if k in cols and cols[k] < len(cells) else None
            if "zone" in cols and cols["zone"] < len(cells):
                m = re.search(r"4[78]", cells[cols["zone"]])
                p["zone"] = int(m.group(0)) if m else None
            if "datum" in cols and cols["datum"] < len(cells):
                p["datum"] = cells[cols["datum"]]
        else:
            nums = [(_num(c), c) for c in cells]
            words = [c for v, c in nums if v is None]
            vals = [v for v, _c in nums if v is not None]
            p["name"] = words[0] if words else ""
            p["N"] = next((v for v in vals if 600000 <= v <= 2300000), None)
            p["E"] = next((v for v in vals if 100000 <= v <= 900000 and v != p["N"]), None)
            p["Z"] = next((v for v in vals if -100 <= v <= 3000 and v not in (p["N"], p["E"])), None)
            if not p["name"]:
                continue
        if p.get("E") is None or p.get("N") is None or not p.get("name"):
            continue
        if p["zone"] is None:
            p["zone"] = 47                  # most of Thailand; a list of the east (zone 48) says so in its zone column
        low = (p["datum"] or "").lower()
        p["datum"] = "Indian 1975" if ("indian" in low or "1975" in low) else "WGS84"
        out.append(p)
    return out


def read_file(path) -> list:
    """Rows of a CSV, TSV, TXT, Excel or PDF file."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        rows = []
        for ws in wb.worksheets:
            rows += [list(r) for r in ws.iter_rows(values_only=True)]
        return rows
    if ext == ".pdf":
        from core import wanic_zoning as Z
        text = Z.read_pdf_text(path)
    else:
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "cp874", "tis-620"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", "replace")
    first = text.strip().splitlines()[0] if text.strip() else ""
    if ext in (".csv", ".tsv") or "," in first or "\t" in first:
        dialect = "excel-tab" if "\t" in first else "excel"
        return list(csv.reader(io.StringIO(text), dialect))
    return [re.split(r"\s{2,}|\t|\s(?=[\d๐-๙,.]{5,})", ln.strip()) for ln in text.splitlines()]


def import_list(province: str, path=None, rows=None, source: str = "", issued: str = "", cancels: bool = False) -> dict:
    """Keep the pegs of a list for ``province``: {"added", "updated", "kept", "count"}. ``cancels`` — the new list
    replaces the old one entirely (the old one cancelled); else it updates the pegs it names."""
    pegs = parse_rows(rows if rows is not None else read_file(path))
    if not pegs:
        raise ValueError("ไม่พบหมุดในไฟล์ — ต้องมีชื่อหมุด ค่า N และ E (หัวตาราง ชื่อหมุด / N / E / Z หรือแถวละ ชื่อ N E Z)")
    d = _load()
    cur = d.get(province) or {"pegs": {}, "lists": []}
    if cancels:
        cur["pegs"] = {}
    today = _dt.date.today().isoformat()
    src = source or (Path(path).name if path else "กรอกเอง")
    added = updated = 0
    for p in pegs:
        old = cur["pegs"].get(p["name"])
        rec = {k: p[k] for k in ("E", "N", "Z", "zone", "datum")}
        rec.update({"source": src, "issued": issued or "", "imported": today})
        if old is None:
            added += 1
        elif any(old.get(k) != rec[k] for k in ("E", "N", "Z")):
            updated += 1
            rec["was"] = {k: old.get(k) for k in ("E", "N", "Z", "source", "issued")}
        cur["pegs"][p["name"]] = rec
    cur["lists"].append({"source": src, "issued": issued or "", "imported": today, "count": len(pegs),
                         "cancels": bool(cancels)})
    d[province] = cur
    _save(d)
    return {"added": added, "updated": updated, "kept": len(cur["pegs"]) - added - updated, "count": len(cur["pegs"])}


def pegs(province: str) -> dict:
    return dict((_load().get(province) or {}).get("pegs") or {})


def provinces() -> list:
    return sorted(k for k, v in _load().items() if (v or {}).get("pegs"))


def near(province: str, e: float, n: float, k: int = 5, zone: int = None) -> list:
    """The ``k`` pegs nearest (e, n): [(name, peg, metres, azimuth° from the point to the peg)]."""
    out = []
    for name, p in pegs(province).items():
        if zone and p.get("zone") and int(p["zone"]) != int(zone):
            continue
        d = math.hypot(p["E"] - e, p["N"] - n)
        az = math.degrees(math.atan2(p["E"] - e, p["N"] - n)) % 360.0
        out.append((name, p, d, az))
    return sorted(out, key=lambda x: x[2])[:k]


def due(province: str, today=None) -> str:
    """'' or the reminder to look for a newer list (the latest import older than REMIND_MONTHS)."""
    lists = (_load().get(province) or {}).get("lists") or []
    if not lists:
        return f"ยังไม่มีรายการหมุดหลักฐานของจังหวัด{province} — นำเข้าไฟล์รายการหมุดจากสำนักงานที่ดินหรือกรมแผนที่ทหาร"
    last = max(x.get("issued") or x.get("imported") or "" for x in lists)
    try:
        d0 = _dt.date.fromisoformat(last[:10])
    except ValueError:
        return ""
    t = today or _dt.date.today()
    months = (t.year - d0.year) * 12 + t.month - d0.month
    if months >= REMIND_MONTHS:
        return (f"รายการหมุดหลักฐานจังหวัด{province} ล่าสุด {last[:10]} (ผ่านมา {months} เดือน) — ตรวจว่ามีประกาศ/รายการ"
                "ฉบับใหม่หรือไม่ แล้วนำเข้า (ฉบับใหม่ปรับปรุงค่าหมุดที่ระบุ ถ้าฉบับเก่ายกเลิกให้ติ๊ก «แทนทั้งชุด»)")
    return ""


def azimuth_dms(a, b) -> str:
    """The azimuth from a to b (E, N) in «ddd mm ss»."""
    x = round((math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0) * 3600.0)
    d, r = divmod(int(x), 3600)
    mi, se = divmod(r, 60)
    return f"{d} {mi:02d} {se:02d}"
