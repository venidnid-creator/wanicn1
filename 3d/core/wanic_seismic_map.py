"""Ss / S1 by district and the Bangkok basin's design spectrum — มยผ. 1301/1302-61 (ฉบับปรับปรุงครั้งที่ 1, 2564).

- ตารางที่ 1.4-1: Ss (0.2 s) and S1 (1 s) of the MCE on rock (vs 760 m/s) for 816 districts in 70 provinces —
  every province but the Bangkok basin. The site class turns them into SDS = ⅔·Fa·Ss, SD1 = ⅔·Fv·S1.
- หัวข้อ 1.4.5.2, รูปที่ 1.4-5, ตารางที่ 1.4-4 / 1.4-5: the basin in 10 zones; the table gives the design values
  (soft clay included) straight — SDS, SD1 and Sa at 0.01–6 s, at damping 2.5 % and 5 %.

The data sits in ``resources/standards/mpy1301_ss_s1.json``, read from the standard's PDF and checked
against its printed pages (owner 26 Dec). Nothing here is guessed: a district not in the tables gives None.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "resources" / "standards" / "mpy1301_ss_s1.json"


def _norm(s: str) -> str:
    """A name compared without spaces, tone marks or the การันต์ (the PDF and the gazetteer spell some apart)."""
    s = str(s or "").replace("อำเภอ", "").replace("เขต", "").replace("อ.", "").replace("จังหวัด", "")
    s = s.replace("จ.", "")
    return re.sub(r"[\s\u0e48-\u0e4c.]", "", s)


@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def provinces() -> list:
    """Every province of the two tables (table 1.4-1 and the basin), sorted."""
    d = data()
    out = set(d["provinces"])
    for m in d["basin"]["zones"].values():
        out.update(m)
    return sorted(out)


def _province_key(province: str):
    n = _norm(province)
    for p in provinces():
        if _norm(p) == n:
            return p
    return None


def districts(province: str) -> list:
    """The districts of the province named in either table, sorted."""
    p = _province_key(province)
    if not p:
        return []
    out = set(data()["provinces"].get(p, {}))
    for m in data()["basin"]["zones"].values():
        ds = m.get(p)
        if isinstance(ds, list):
            out.update(ds)
    return sorted(out)


def basin_zone(province: str, district: str = "") -> int:
    """The zone 1–10 of รูปที่ 1.4-5, 0 when outside the basin. A province all in the basin needs no district;
    for one that is partly in it the district decides."""
    p = _province_key(province)
    if not p:
        return 0
    nd = _norm(district)
    for z, m in data()["basin"]["zones"].items():
        ds = m.get(p)
        if ds == "*":
            return int(z)
        if isinstance(ds, list) and nd and any(_norm(x) == nd for x in ds):
            return int(z)
    return 0


def ss_s1(province: str, district: str = "") -> dict | None:
    """{"Ss", "S1", "district", "how"} from ตารางที่ 1.4-1. With the district, its own values ("how" "district");
    without (or not found), the largest of the province (the safe side, "how" "province max"). None outside
    the table (the basin, or no such province)."""
    p = _province_key(province)
    rows = data()["provinces"].get(p or "", {})
    if not rows:
        return None
    nd = _norm(district)
    if nd:
        for k, (ss, s1) in rows.items():
            if _norm(k) == nd:
                return {"Ss": ss, "S1": s1, "district": k, "province": p, "how": "district"}
    return {"Ss": max(v[0] for v in rows.values()), "S1": max(v[1] for v in rows.values()),
            "district": "", "province": p, "how": "province max"}


def district_in(province: str, text: str) -> str:
    """The district of the province written in a free text (the drawings' location, «อ.เมือง…»)."""
    t = _norm(text)
    if not t:
        return ""
    best = ""
    for k in districts(province):
        nk = _norm(k)
        if nk and nk in t and len(nk) > len(_norm(best)):
            best = k
    return best


def basin_values(zone: int, damping: float = 5.0) -> dict:
    """{"T": [...], "Sa": [...], "SDS", "SD1"} of the zone at damping 5 % (RC ≤ 60 m) or 2.5 % (steel, taller)."""
    b = data()["basin"]
    tab = b["damp2.5" if damping < 4.0 else "damp5"][str(int(zone))]
    return {"T": list(b["T"]), "Sa": list(tab), "SDS": tab[1], "SD1": tab[3]}


def basin_sa(zone: int, T: float, damping: float = 5.0) -> float:
    """Sa (g) at period T from the zone's row, straight lines between the table's periods (constant beyond)."""
    v = basin_values(zone, damping)
    Ts, Sa = v["T"], v["Sa"]
    if T <= Ts[0]:
        return Sa[0]
    for (t0, s0), (t1, s1) in zip(zip(Ts, Sa), zip(Ts[1:], Sa[1:])):
        if T <= t1:
            return s0 + (s1 - s0) * (T - t0) / (t1 - t0)
    return Sa[-1]
