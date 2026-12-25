# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ออกแบบโครงสร้าง คสล.: the reinforcement of the building's members —
read from the marks (F, PC, C, GB/B/RB, S) the building designer keeps —
checked against the basic detailing rules, and taken off by bar size.

These are DETAILING checks (minimum and maximum steel, bar spacing, ties
and stirrups, cover, lap lengths) in the spirit of the วสท. / ACI rules
and the DPT standard drawings, not a strength design: the member sizes and
bars are the designer's, and the drawings still need an engineer's check.

Bars are written as the drawings write them: ``4-DB12`` (four bars),
``DB12@0.15`` / ``RB9@0.20`` (a spacing in metres), ``RB6@0.15`` (ties).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

#: Yield strength (ksc) of the bar grades: RB = SR24, DB = SD40 (the
#: standard drawings' defaults).
FY = {"RB": 2400.0, "DB": 4000.0}
GRADE = {"RB": "SR24", "DB": "SD40"}
#: Bar sizes on the Thai market (mm).
SIZES = {"RB": (6, 9, 12, 15, 19, 25), "DB": (10, 12, 16, 20, 25, 28, 32)}
#: มยผ. 1101-64 ตาราง 13 (คอนกรีตหล่อในที่): (1) หล่อติดดิน 75 · (2) สัมผัสดินหรือถูกแดดฝน 40 (เหล็ก ≤ 16 มม.),
#: 50 (> 16 มม.) · (3) ไม่สัมผัสดิน/แดดฝน: พื้น 20 · คาน 30 · เสา 35 มม. — พื้นภายนอก/วางบนดิน and คานคอดิน
#: are (2): 40 mm (the 15 Dec standards check; it was 30)
COVER = {"footing": 0.075, "stump": 0.040, "column": 0.035, "beam": 0.030, "slab": 0.020, "slab_ext": 0.040,
         "beam_ground": 0.040, "beam_ext": 0.040}


def crack_smax(bar, cover: float) -> float:
    """The bar spacing (m) that keeps the cracks fine — ACI 318 24.3.2 (beams and one-way slabs):
    s ≤ 380(280/fs) − 2.5cc ≤ 300(280/fs) mm, fs = ⅔fy in MPa (the code's own service stress),
    cc the clear cover to the bar (mm). SR24 ≈ 0.53 m, SD40 ≈ 0.32 m (9 Dec «รอยร้าวหลัง fs 2000»)."""
    fy = float(getattr(bar, "fy", 0) or FY.get(getattr(bar, "kind", "DB"), 4000.0))
    fs = 2.0 / 3.0 * fy * 0.0980665                                            # MPa
    cc = cover * 1000.0
    return min(380.0 * 280.0 / fs - 2.5 * cc, 300.0 * 280.0 / fs) / 1000.0


#: rooms open to the weather (as wanic_building.OPEN_OUT_WORDS) — their slab is «พื้นภายนอก»
OUT_ROOM_WORDS = ("ระเบียง", "ที่จอดรถ", "โรงรถ", "ชานบ้าน", "หน้าบ้าน", "ทางเดินภายนอก", "ลานซักล้าง", "ซักล้าง",
                  "ดาดฟ้า", "กันสาด")


def slab_cover(spec=None, room=None) -> float:
    """The cover of a slab (m) — the owner's general notes (แบบ S-01 ข้อ 5): พื้นภายใน 20 มม. · พื้นภายนอก 30 มม.
    A slab is «ภายนอก» when its mark says so (``exterior`` 1 — ระเบียง, ที่จอดรถ, ดาดฟ้า) or it is cast on
    the ground (``ground`` 1: its underside against the soil) or its room is open to the weather (ระเบียง,
    ที่จอดรถ, ดาดฟ้า … by the room's name); its own ``cover`` when larger."""
    sp = spec or {}

    def _f(k):
        try:
            return float(sp.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0
    out = any(w in str((room or {}).get("name") or "") for w in OUT_ROOM_WORDS)
    base = COVER["slab_ext"] if (_f("exterior") or _f("ground") or out) else COVER["slab"]
    return max(base, _f("cover"))


def cover_of(spec, kind="column") -> float:
    """The cover of a column / stump mark: its own (ทนไฟ, ประกาศ มท. 2567 ตาราง 18) or the default;
    a stump stands in the soil — มยผ. 1101-64 ตาราง 13 (2): 40 mm for bars ≤ 16 mm, 50 mm above."""
    try:
        v = float((spec or {}).get("cover") or 0)
    except (TypeError, ValueError):
        v = 0.0
    base = COVER[kind]
    if kind == "stump":
        main = parse_bar((spec or {}).get("main"))
        if main and main.d > 16:
            base = 0.050
    elif kind == "beam" and (spec or {}).get("ground"):
        # คานคอดิน stands in the soil: ตาราง 13 (2) 40 mm, 50 mm for bars over 16 mm
        big = max((b_.d for b_ in (parse_bar((spec or {}).get(k)) for k in ("top", "bot")) if b_), default=0)
        base = 0.050 if big > 16 else COVER["beam_ground"]
    elif kind == "beam" and (spec or {}).get("exterior"):
        # คานภายนอก: a face in the sun and rain — ตาราง 13 (2) 40 mm, 50 mm for bars over 16 mm
        big = max((b_.d for b_ in (parse_bar((spec or {}).get(k)) for k in ("top", "bot")) if b_), default=0)
        base = 0.050 if big > 16 else COVER["beam_ext"]
    return max(v, base) if v else base


def col_clear(b: float, h: float, main, tie_d: float = 6, cover: float = 0.035):
    """The clear gap (m) between the main bars of a tied column and the least it may be — ACI 318 25.2.3 /
    วสท. 1008: ≥ 1.5 db and ≥ 4 cm. The bars run evenly around the four faces (⌈n/4⌉+1 a face)."""
    k = math.ceil(main.n / 4) + 1
    side = min(b, h) - 2 * cover - 2 * tie_d / 1000.0
    gap = (side - k * main.d / 1000.0) / (k - 1)
    return gap, max(0.04, 1.5 * main.d / 1000.0)
WASTE = 0.05                                    # cutting waste on the take-off
TIE_WIRE_KG_PER_T = 30.0                        # ลวดผูกเหล็ก 30 กก./ตัน — หลักเกณฑ์กรมบัญชีกลาง หน้า 66 (as the BOQ)

_BAR = re.compile(r"^\s*(?:(\d+)\s*[-×x]\s*)?(RB|DB|SR|SD)\s*(\d+)\s*(?:@\s*([\d.]+))?\s*$", re.I)


@dataclass
class Bar:
    kind: str                 # "RB" or "DB"
    d: int                    # diameter, mm
    n: int = 0                # a count ("4-DB12") …
    s: float = 0.0            # … or a spacing in m ("DB12@0.15")
    text: str = ""

    @property
    def area(self) -> float:
        """One bar's area, cm²."""
        return math.pi * (self.d / 10.0) ** 2 / 4.0

    @property
    def kg_m(self) -> float:
        """Weight per metre by the มอก. 20 / 24 table (มยผ. 1103-52 ตาราง 2, 4) — kg/m."""
        from core.wanic_std2569 import kg_per_m
        return kg_per_m(self.kind, self.d)

    @property
    def fy(self) -> float:
        return FY[self.kind]


def spacing(s) -> str:
    """A bar spacing written the same in the calc book and every drawing
    (the owner: the drawings follow the calculation): 0.2 → «0.20»,
    0.125 → «0.125», 0.175 → «0.175» — never rounded to 0.12."""
    if s is None:
        return "-"
    t = f"{float(s):.3f}".rstrip("0")
    return t if len(t.split(".")[1]) >= 2 else f"{float(s):.2f}"


#: the largest bar a house beam is given before the beam is made bigger (owner 9 Dec «แก้ไขให้ผ่าน»: one row, ≤ DB20)
BEAM_BAR_MAX = 20


def beam_clear(spec, bar) -> "float | None":
    """The clear gap (m) between the bars of one layer across a beam: (b − 2 cover − 2 stirrups − n d)/(n − 1)."""
    if not bar or not bar.n or bar.n < 2:
        return None
    b = float(spec.get("b", 0.2) or 0.2)
    st = parse_bar(spec.get("stir"))
    return (b - 2 * cover_of(spec, "beam") - 2 * (st.d if st else 6) / 1000.0 - bar.n * bar.d / 1000.0) / (bar.n - 1)


def beam_depth(spec) -> float:
    """d (m) of a beam: h less the cover, the stirrup and half the bottom bar -- the one value of the
    calculation, the calc book and the drawings (a 9 Dec review: it was 6 + 6 mm or 12 mm by place,
    whatever the bars)."""
    h = float(spec.get("h", 0.4) or 0.4)
    st, main = parse_bar(spec.get("stir")), parse_bar(spec.get("bot"))
    return h - cover_of(spec, "beam") - (st.d if st else 6) / 1000.0 - (main.d if main else 12) / 2000.0


def end_stirrups(spec) -> tuple:
    """(zone m, spacing m) of the closer stirrups at each end of a beam —
    over 2h from the support, at min(s, d/4) taken down to 2.5 cm (at
    least 5 cm); the one rule of the calc book and the drawings."""
    h = float(spec.get("h", 0.4) or 0.4)
    st = parse_bar(spec.get("stir"))
    s = (st.s if st and st.s else 0.15)
    d = beam_depth(spec)
    e = min(s, d / 4)
    e = max(math.floor(e / 0.025 + 1e-9) * 0.025, 0.05)
    return 2 * h, min(e, s)


def stirrup_count(L: float, spec) -> int:
    """Stirrups of a beam span of clear length ``L`` (m): closer over 2h at
    each end (:func:`end_stirrups`), the spacing of the settings between —
    one count for the calc book, the drawings, the BOQ and the cutting list."""
    st = parse_bar(spec.get("stir"))
    s = st.s if st and st.s else 0.15
    zone, e = end_stirrups(spec)
    zone = min(zone, L / 3)
    mid = max(L - 2 * zone, 0.0)
    return 2 * int(math.ceil(zone / e - 1e-9)) + int(math.ceil(mid / s - 1e-9)) + 1


#: เสาในพื้นที่เสี่ยงแผ่นดินไหว (คู่มืออาคารขนาดเล็ก กรมโยธาธิการฯ): ปลอกช่วง 0.50 ม. บน-ล่างของทุกชั้น,
#: ช่วงกลาง @≤ 0.20 ม. — ช่วงปลาย @0.075 ม. ตามแบบบ้านต้านแผ่นดินไหวของกรมโยธาฯ (S-15: ป.RB6@0.075) และ
#: ≤ 8 เท่าเหล็กยืน DB12 (9.6 ซม.) ≤ ครึ่งด้านแคบของเสา 20 ซม. (ACI 318 18.4.3.3) — คู่มือกำหนด ≤ 0.10 ม.
COL_END_ZONE, COL_END_S, COL_MID_S = 0.50, 0.075, 0.20


def column_tie_z(z0: float, z1: float, s: float, seismic: bool = False) -> list:
    """The levels of a column's ties from ``z0`` up to ``z1`` (both ends included): at the spacing ``s``,
    or — in the seismic law's area — closer over 50 cm at the top and the bottom. One rule for the
    drawings, the BOQ and the cutting list."""
    s = s if s and s > 0 else 0.15
    if not seismic:
        n = int(math.floor((z1 - z0) / s + 1e-9))
        return [z0 + i * s for i in range(n + 1)]
    e, m = min(s, COL_END_S), min(s, COL_MID_S)
    out, z = [], z0
    while z <= z1 + 1e-9:
        out.append(z)
        near = (z - z0) < COL_END_ZONE - 1e-9 or (z1 - z) <= COL_END_ZONE + 1e-9
        z += e if near or (z1 - (z + m)) < COL_END_ZONE - 1e-9 else m
    return out


def column_tie_count(L: float, s: float, seismic: bool = False) -> int:
    return len(column_tie_z(0.0, L, s, seismic))


def pile_embed(spec) -> float:
    """How far the pile heads go into the cap (m): กฎกระทรวงฐานราก 2566 ข้อ 22 — 0.15 m under a single
    pile, 0.075 m in a group; 0 for a footing on the soil."""
    try:
        n = int((spec or {}).get("piles") or 0)
    except (TypeError, ValueError):
        n = 0
    return 0.0 if n <= 0 else (0.15 if n == 1 else 0.075)


def mesh_bottom_cover(spec) -> float:
    """The footing mesh's height over the underside (m): the cover, or on the pile heads when they go
    in deeper (a single pile) — one value for the calc, the 3D bars, the drawings and the cutting list."""
    return max(COVER["footing"], pile_embed(spec))


def mesh_count(width: float, s: float, cover: float | None = None) -> int:
    """Bars of a footing mesh at spacing ``s`` across ``width`` inside the
    cover — one count for the calc book, the drawings, the BOQ and the
    cutting list."""
    if not s or s <= 0:
        return 0
    cv = COVER["footing"] if cover is None else cover
    return int(math.floor(max(width - 2 * cv, 0.0) / s + 1e-9)) + 1


def parse_bar(text) -> Bar | None:
    """``"4-DB12"`` → Bar(DB, 12, n=4); ``"RB9@0.20"`` → Bar(RB, 9, s=0.20);
    ``None`` for text that is not a bar."""
    m = _BAR.match(str(text or "").replace("Ø", "").replace("ø", ""))
    if not m:
        return None
    kind = m.group(2).upper()
    kind = {"SR": "RB", "SD": "DB"}.get(kind, kind)
    return Bar(kind, int(m.group(3)), int(m.group(1) or 0), float(m.group(4) or 0.0), str(text).strip())


#: มยผ. 1103-52 ข้อ 5.5.3.1 (owner, 1 Dec «ให้ได้มาตรฐาน»): the lap of a bar — deformed SD30 30 d · SD40 36 d ·
#: SD50 45 d — never under 0.30 m. Round bars: the owner's own general notes (แบบ S-01 «สำหรับเหล็กกลมให้ใช้ระยะทาบ
#: 2 เท่าของเหล็กข้ออ้อย SD30» = 2 × 26 d) are stricter than มยผ.'s 40 d — the stricter one, 52 d
LAP_D = {"RB": 52, "SD30": 30, "SD40": 36, "SD50": 45}
DB_GRADE = "SD40"                       # the deformed bars of the job (fy 4,000 — วสท. / มอก. 24)


#: the concrete the laps are worked for (fc′, กก./ตร.ซม. — the design default; wanic_calc sets it per job)
LAP_FC = 240.0
FY_GRADE = {"SD30": 3000.0, "SD40": 4000.0, "SD50": 5000.0}


def aci_lap_d(d_mm: float, grade: str = None, fc: float = None) -> int:
    """ACI 318-19 25.5.2 class B tension lap = 1.3 ℓd, ℓd by 25.4.2.3 (ψt ψe ψs λ = 1, clear cover and spacing
    ≥ db): ℓd/db = fy/(2.1√fc′) MPa for bars to No. 19 (DB20), fy/(1.7√fc′) above — in กก./ตร.ซม. fy/(6.71√fc′)
    and fy/(5.43√fc′). Rounded up to a whole d."""
    fy = FY_GRADE.get(grade or DB_GRADE, 4000.0)
    fc = float(fc or LAP_FC)
    k = 6.706 if d_mm <= 20 else 5.428
    return math.ceil(1.3 * fy / (k * math.sqrt(fc)))


def lap_length(bar: Bar, grade: str = None, fc: float = None) -> float:
    """Tension lap (ม.): the longer of มยผ. 1103-52 (SD30 30 d, SD40 36 d, SD50 45 d) and ACI 318 class B
    (``aci_lap_d`` — owner, 15 Dec «ทำ»: never shorter than ACI); round bars 52 d (the owner's notes,
    2 × SD30); ≥ 0.30 m."""
    if bar.kind != "DB":
        return max(LAP_D["RB"] * bar.d / 1000.0, 0.30)
    k = max(LAP_D.get(grade or DB_GRADE, 36), aci_lap_d(bar.d, grade, fc))
    return max(k * bar.d / 1000.0, 0.30)


def db_lap_d(d_mm: float = 20) -> int:
    """The lap of a deformed bar of ``d_mm`` in diameters, as ``lap_length`` takes it."""
    return max(LAP_D.get(DB_GRADE, 36), aci_lap_d(d_mm))


def db_lap_label() -> str:
    """«51d (≤DB20) / 62d (≥DB25)» — for notes that give one figure for every deformed bar."""
    return f"{db_lap_d(20)}d (≤DB20) / {db_lap_d(25)}d (≥DB25)"


def lap_short() -> str:
    """The lap rule in one line for tables and details: «SD40 50d (≤DB20) · 62d (≥DB25) · RB 52d (งอขอ) ≥ 0.30 ม.»
    — the numbers ``lap_length`` uses (one source)."""
    a, b = (max(LAP_D.get(DB_GRADE, 36), aci_lap_d(dd)) for dd in (20, 25))
    return f"{DB_GRADE} {a}d (≤DB20) · {b}d (≥DB25) · RB {LAP_D['RB']}d (งอขอ) ≥ 0.30 ม."


def cover_text() -> str:
    """The covers as the drawings use them (COVER) — one text for the calc book and the general notes."""
    c = {k: v * 100 for k, v in COVER.items()}
    return (f"คาน {c['beam']:g} ซม. · เสา {c['column']:g} ซม. · ตอม่อ {c['stump']:g} ซม. · พื้นภายใน {c['slab']:g} ซม. · "
            f"พื้นภายนอก/วางบนดิน {c['slab_ext']:g} ซม. · คานคอดิน/คานภายนอก {c['beam_ground']:g} ซม. (เหล็ก > 16 มม. 5 ซม.) · "
            f"ฐานราก {c['footing']:g} ซม. (มยผ. 1101-64 ตาราง 13)")


def lap_text() -> str:
    """The lap rule as the notes print it — the same numbers ``lap_length`` uses (one source)."""
    a, b = (max(LAP_D.get(DB_GRADE, 36), aci_lap_d(dd)) for dd in (20, 25))
    return (f"เหล็กข้ออ้อย {DB_GRADE} ไม่น้อยกว่า {a} เท่า (DB20 ลงมา) และ {b} เท่า (DB25 ขึ้นไป) เหล็กกลมไม่น้อยกว่า "
            f"{LAP_D['RB']} เท่าของเส้นผ่านศูนย์กลาง และไม่น้อยกว่า 30 ซม. (ค่ามากกว่าของ มยผ. 1103-52 {LAP_D.get(DB_GRADE, 36)} เท่า "
            f"กับ ACI 318 ทาบแบบ B = 1.3 ℓd ที่ fc′ {LAP_FC:g} · เหล็กกลม 2 เท่าของ SD30)")


def hook_90(bar: Bar) -> float:
    """มยผ. 1103-52 ข้อ 5.3.4.1: a 90° hook runs on 12 d (DB, and RB ≥ 15 mm)."""
    return 12 * bar.d / 1000.0


def hook_180(bar: Bar) -> float:
    """ข้อ 5.3.4.1 (2): RB under 15 mm — a 180° hook running on 4 d, at least 60 mm; ACI 318-19 25.3.1 asks
    4 d and at least 65 mm — the larger (owner 25 Dec «ตรวจสอบเหล็ก ว่าเป็นไปตาม วสท และมาตรฐานอื่น ๆ»)."""
    return max(4 * bar.d / 1000.0, 0.065)


def bend_diameter(bar: Bar, tie: bool = False) -> float:
    """The least inside diameter a bar is bent round (ม.) — ACI 318-19 ตาราง 25.3.1 (main bars: Ø10–25 6 d,
    Ø28–36 8 d) and 25.3.2 (stirrups and ties Ø ≤ 16: 4 d; larger as main bars)."""
    if tie and bar.d <= 16:
        return 4 * bar.d / 1000.0
    return (6 if bar.d <= 25 else 8) * bar.d / 1000.0


def bend_text() -> str:
    """The bending rule as the general notes print it (one source with ``bend_diameter``)."""
    return ("การดัดเหล็ก: ดัดเย็น ห้ามเผาไฟ เส้นผ่านศูนย์กลางภายในส่วนดัดไม่น้อยกว่า 6 เท่า (Ø10–25 มม.) "
            "และ 8 เท่า (Ø28 มม. ขึ้นไป) ของเส้นผ่านศูนย์กลางเหล็ก · เหล็กปลอก Ø16 มม. ลงมา 4 เท่า (ACI 318-19 ตาราง 25.3.1–25.3.2) · "
            "ขอ 90° ยื่น 12d · ขอ 180° ยื่น 4d ไม่น้อยกว่า 6.5 ซม. · ขอปลอก 135° ยื่น 6d ไม่น้อยกว่า 7.5 ซม.")


def foot_leg(bar: Bar, room: float = 9.9) -> float:
    """The 90° leg of a stump bar on the footing mesh (owner, 1 Dec «เหล็กตีน … ให้ยาวกว่านี้ตามมาตรฐาน»):
    12 d (มยผ. 1103-52 ข้อ 5.3.4.1) and at least 0.30 m — never past the footing's edge (``room``)."""
    return max(min(max(hook_90(bar), 0.30), room), hook_90(bar))


def beam_end_leg(bar: Bar, h: float, top: bool = True) -> float:
    """The 90° leg of a beam bar at an outer end (owner, 1 Dec «เหล็กเสริมในปลายคานต้องลงมาอีก»): the top
    bars turn down to the bottom bars (the beam's depth less the covers), the bottom bars up 12 d —
    never under 12 d."""
    if top:
        return max(h - 2 * COVER["beam"] - 0.02, hook_90(bar))
    return max(hook_90(bar), 0.15)


def slab_top_pieces(E, raw: bool = False) -> list:
    """เหล็กเสริมบนของพื้น over every edge on a beam (owner, 1 Dec — the standard details he sent):
    from the beam into the slab Ln/3 where the slab goes on (an inner edge), Ln/4 with a 90° hook down
    into the beam at an outer edge; at the slab's bar spacing. [(slab, edge (a, b), inward (nx, ny),
    length into the slab, hooked, bar, count)] — the 3-D, the take-off and the cutting list."""
    lib = E["lib"]
    from core import wanic_building as B_
    out = []
    by_floor: dict = {}
    for sl in E["slabs"]:
        by_floor.setdefault(sl.get("floor", 0), []).append(sl["room"])
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"], {})
        bar = parse_bar(sp.get("bars"))
        if not bar or not bar.s or B_.is_precast(sp) or int(float(sp.get("ground") or 0)):
            continue
        rm = sl["room"]
        x0, y0 = float(rm["x"]), float(rm["y"])
        x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
        others = [r for r in by_floor.get(sl.get("floor", 0), []) if r is not rm]
        for (a, b), n, Ln in ((((x0, y0), (x1, y0)), (0.0, 1.0), y1 - y0), (((x1, y0), (x1, y1)), (-1.0, 0.0), x1 - x0),
                              (((x1, y1), (x0, y1)), (0.0, -1.0), y1 - y0), (((x0, y1), (x0, y0)), (1.0, 0.0), x1 - x0)):
            mx, my = (a[0] + b[0]) / 2 - n[0] * 0.05, (a[1] + b[1]) / 2 - n[1] * 0.05
            inner = any(float(r["x"]) - 1e-6 <= mx <= float(r["x"]) + float(r["w"]) + 1e-6 and
                        float(r["y"]) - 1e-6 <= my <= float(r["y"]) + float(r["d"]) + 1e-6 for r in others)
            Le = math.dist(a, b)
            cnt = mesh_count(Le, bar.s, 0.05)
            if not raw and bentup_on(E):
                cnt -= cnt // 2                  # every other one is a cranked bottom bar (คอม้า)
            out.append((sl, (a, b), n, Ln / 3.0 if inner else Ln / 4.0, not inner, bar, cnt))
    return out


def bentup_on(E) -> bool:
    """เหล็กคอม้า (owner's list; the standard slab detail): the slabs' bottom bars, every other one,
    cranked up at Ln/5 from the beam's face to run over the beam as a top bar."""
    return bool(int(float((E.get("settings") or {}).get("slab_bentup") or 0)))


def slab_bent_bars(E) -> list:
    """[{"sl", "axis" "x"/"y", "bar", "nb", "L" (beam centre to centre), "shape" [(u, z)], "len",
    "outer" (at u=0, at u=L)}] — the cranked bars of every cast, suspended slab, both ways, when
    :func:`bentup_on`. ``shape`` runs along the span from u = 0 (the room's edge, the beam's centre
    line) with z from the slab's soffit; one bar of the ``nb`` alike. The 3-D, the take-off, the
    cutting list and the slab section read these."""
    if not bentup_on(E):
        return []
    lib = E["lib"]
    from core import wanic_building as B_
    bw = float(lib.get("B1", {}).get("b", 0.2))
    tops = {}
    for sl, (a, b), n, Lin, hooked, bar, cnt in slab_top_pieces(E, raw=True):
        tops[(id(sl), n)] = hooked
    out = []
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"], {})
        bar = parse_bar(sp.get("bars"))
        if not bar or not bar.s or B_.is_precast(sp) or int(float(sp.get("ground") or 0)):
            continue
        rm = sl["room"]
        t = float(sp.get("t", 0.10))
        c = slab_cover(sp, sl.get("room"))
        zb, zt = c + bar.d / 2000.0, t - c - bar.d / 2000.0
        hr = zt - zb                                         # the crank's rise (45°)
        for axis, L, W, oa, ob in (("x", float(rm["w"]), float(rm["d"]), (1.0, 0.0), (-1.0, 0.0)),
                                   ("y", float(rm["d"]), float(rm["w"]), (0.0, 1.0), (0.0, -1.0))):
            Ln = max(L - bw, 0.5)
            out_a, out_b = tops.get((id(sl), oa), True), tops.get((id(sl), ob), True)
            ua, ub = bw / 2 + Ln / 5, L - bw / 2 - Ln / 5            # the bends at the bottom
            sa = (-bw / 2 + c) if out_a else (-bw / 2 - Ln / 3)       # outer: to the beam's far face
            sb = (L + bw / 2 - c) if out_b else (L + bw / 2 + Ln / 3)  # inner: on over the next slab
            shape = []
            if out_a:
                shape.append((sa, zt - hook_90(bar)))
            shape += [(sa, zt), (ua - hr, zt), (ua, zb), (ub, zb), (ub + hr, zt), (sb, zt)]
            if out_b:
                shape.append((sb, zt - hook_90(bar)))
            ln = sum(math.dist(p, q) for p, q in zip(shape, shape[1:]))
            nb = mesh_count(W, bar.s, 0.05) // 2
            if nb:
                out.append({"sl": sl, "axis": axis, "bar": bar, "nb": nb, "L": L, "shape": shape, "len": ln,
                            "outer": (out_a, out_b)})
    return out


def column_bar_points(b: float, h: float, cover: float, n: int) -> list:
    """The main bars round a column section (corners first, then the faces evenly) — (x, y) from the
    centre to the bars' centres; the 3-D draws these and the cross ties are set from them."""
    cx, cy = b / 2 - cover, h / 2 - cover
    nb = max(int(n), 4)
    per = [(-cx, -cy), (cx, -cy), (cx, cy), (-cx, cy)]
    sides = [((-cx, -cy), (cx, -cy)), ((cx, cy), (-cx, cy)), ((cx, -cy), (cx, cy)), ((-cx, cy), (-cx, -cy))]
    counts = [0, 0, 0, 0]
    for k in range(nb - 4):                     # round the faces in turn, then evenly along each
        counts[k % 4] += 1
    for f_, ((ax, ay), (bx, by)) in enumerate(sides):
        m_ = counts[f_]
        for i in range(1, m_ + 1):
            t = i / (m_ + 1)
            per.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return per[:nb]


TIE_FREE = 0.15                         # a bar further than this (clear) from a held bar needs its own tie


def column_cross_ties(b: float, h: float, cover: float, main: Bar) -> list:
    """ปลอกกากบาท / ปลอกเสริม (owner, 1 Dec — the standard tie patterns): every bar between the corners
    held by a cross tie (135° hooks) when the clear gap to the next held bar is over 15 cm —
    [((x, y), (x, y))] across the section through the bars that need it."""
    if not main or not main.n or main.n <= 4:
        return []
    pts = column_bar_points(b, h, cover, main.n)
    cx, cy = b / 2 - cover, h / 2 - cover
    out = []
    for face_y, axis in ((-cy, "x"), (-cx, "y")):
        if axis == "x":
            xs = sorted({round(p[0], 4) for p in pts if abs(p[1] - face_y) < 1e-6})
        else:
            xs = sorted({round(p[1], 4) for p in pts if abs(p[0] - face_y) < 1e-6})
        if len(xs) < 3:
            continue
        gap = (xs[1] - xs[0]) - main.d / 1000.0
        if gap <= TIE_FREE:
            continue
        for v in xs[1:-1]:
            out.append(((v, -cy), (v, cy)) if axis == "x" else ((-cx, v), (cx, v)))
    return out


def stirrup_hook(bar: Bar) -> float:
    """ข้อ 5.3.4.2: stirrups and ties — a 135° hook running on 6 d (≤ 25 mm), at least 75 mm."""
    return max(6 * bar.d / 1000.0, 0.075)


@dataclass
class Check:
    ok: bool
    text: str


@dataclass
class Result:
    mark: str
    kind: str
    checks: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    def lines(self) -> list[str]:
        return [("✓ " if c.ok else "⚠ ") + c.text for c in self.checks]


def _need(ok, good, bad) -> Check:
    return Check(bool(ok), good if ok else bad)


def check(mark: str, spec: dict) -> Result:
    """The detailing checks of one mark of the library."""
    kind = spec.get("kind", "")
    r = Result(mark, kind)
    C = r.checks.append
    if kind == "footing":
        w, l, t = (float(spec.get(k, 0) or 0) for k in ("w", "l", "t"))
        bar = parse_bar(spec.get("bars"))
        C(_need(t >= 0.20, f"ความหนาฐาน {t:.2f} ม. (ไม่น้อยกว่า 0.20 ม.)",
                f"ฐานหนา {t:.2f} ม. — บางกว่า 0.20 ม."))
        if not bar or not bar.s:
            C(Check(False, f"เหล็กตะแกรง «{spec.get('bars', '')}» อ่านไม่ได้ — เขียนแบบ DB12@0.15"))
            return r
        rho = 0.0018 if bar.kind == "DB" else 0.0020
        need = rho * 100 * t * 100                          # cm² per metre width
        have = bar.area / bar.s
        C(_need(have >= need - 1e-9, f"เหล็กตะแกรง {have:.2f} ≥ {need:.2f} ตร.ซม./ม. ({rho} bt)",
                f"เหล็กตะแกรง {have:.2f} ตร.ซม./ม. น้อยกว่าขั้นต่ำ {need:.2f} ({rho} bt)"))
        smax = min(3 * t, 0.45)
        C(_need(bar.s <= smax + 1e-9, f"ระยะเรียง {bar.s:.2f} ≤ {smax:.2f} ม. (3t, 0.45 ม.)",
                f"ระยะเรียง {bar.s:.2f} ม. ห่างเกิน {smax:.2f} ม."))
        C(_need(bar.d >= 12 if bar.kind == "DB" else bar.d >= 12,
                f"เหล็ก Ø{bar.d} มม. (ไม่เล็กกว่า 12 มม.)", f"เหล็ก Ø{bar.d} มม. เล็กกว่า 12 มม."))
        C(Check(True, f"ระยะหุ้ม {COVER['footing'] * 100:.1f} ซม. · ทาบเหล็ก {lap_length(bar):.2f} ม."))
        if int(spec.get("piles") or 0) >= 1:
            pb = float(spec.get("pile_b") or 0.18)
            C(_need(min(w, l) >= pb + 2 * 0.15, f"ขอบฐานห่างเข็มไม่น้อยกว่า 0.15 ม.",
                    f"ฐาน {min(w, l):.2f} ม. แคบไป — ขอบห่างเข็ม {pb:.2f} ม. น้อยกว่า 0.15 ม."))
    elif kind in ("stump", "column"):
        b, h = float(spec.get("b", 0) or 0), float(spec.get("h", 0) or 0)
        main, tie = parse_bar(spec.get("main")), parse_bar(spec.get("tie"))
        C(_need(min(b, h) >= 0.15, f"หน้าตัด {b:.2f}×{h:.2f} ม. (ด้านแคบไม่น้อยกว่า 0.15 ม.)",
                f"หน้าตัด {b:.2f}×{h:.2f} ม. — ด้านแคบเล็กกว่า 0.15 ม."))
        if not main or not main.n:
            C(Check(False, f"เหล็กยืน «{spec.get('main', '')}» อ่านไม่ได้ — เขียนแบบ 4-DB12"))
        else:
            ag = b * h * 1e4
            rho = main.n * main.area / ag if ag else 0.0
            C(_need(0.01 - 1e-9 <= rho <= 0.08, f"เหล็กยืน {main.n}-{main.kind}{main.d} = {rho * 100:.2f}% "
                    f"ของหน้าตัด (1–8%)", f"เหล็กยืน {rho * 100:.2f}% ของหน้าตัด — ต้องอยู่ระหว่าง 1–8%"))
            C(_need(main.n >= 4, f"เหล็กยืน {main.n} เส้น (อย่างน้อย 4)", f"เหล็กยืน {main.n} เส้น — น้อยกว่า 4"))
            C(_need(main.d >= 12, f"เหล็กยืน Ø{main.d} มม. (ไม่เล็กกว่า 12)",
                    f"เหล็กยืน Ø{main.d} มม. เล็กกว่า 12 มม."))
            if main.n >= 4 and min(b, h) > 0:
                gap, gmin = col_clear(b, h, main, tie.d if tie else 6, cover_of(spec, kind))
                # to the half millimetre (as drawn)
                C(_need(gap >= gmin - 5e-4, f"ระยะช่องว่างเหล็กยืน {gap * 100:.1f} ≥ {gmin * 100:.1f} ซม. (1.5d, 4 ซม.)",
                        f"เหล็กยืน {main.n}-{main.kind}{main.d} แน่นไป — ช่องว่าง {gap * 100:.1f} ซม. "
                        f"น้อยกว่า {gmin * 100:.1f} ซม. (1.5d, 4 ซม.)"))
            k = LAP_D["RB"] if main.kind != "DB" else LAP_D.get(DB_GRADE, 36)
            C(Check(True, f"ทาบเหล็กยืน {lap_length(main):.2f} ม. ({k}d)"))
        if not tie or not tie.s:
            C(Check(False, f"เหล็กปลอก «{spec.get('tie', '')}» อ่านไม่ได้ — เขียนแบบ RB6@0.15"))
        elif main and main.n:
            smax = min(16 * main.d / 1000.0, 48 * tie.d / 1000.0, min(b, h))
            C(_need(tie.s <= smax + 1e-9, f"ปลอก @{spacing(tie.s)} ≤ {smax:.2f} ม. (16d, 48dปลอก, ด้านแคบ)",
                    f"ปลอก @{spacing(tie.s)} ม. ห่างเกิน {smax:.2f} ม. (16d, 48dปลอก, ด้านแคบ)"))
            # the tie's size by the main bars (course, Lesson 14 · ACI 7.10.5): ≥ 6 mm for bars to 20 mm,
            # ≥ 9 mm for 25–32 mm, ≥ 12 mm past that
            dt = 6 if main.d <= 20 else 9 if main.d <= 32 else 12
            C(_need(tie.d >= dt, f"ปลอก Ø{tie.d} มม. ≥ {dt} มม. (เหล็กยืน Ø{main.d})",
                    f"ปลอก Ø{tie.d} มม. เล็กไป — เหล็กยืน Ø{main.d} ต้องใช้ปลอก ≥ {dt} มม."))
    elif kind == "beam":
        b, h = float(spec.get("b", 0) or 0), float(spec.get("h", 0) or 0)
        top, bot, stir = (parse_bar(spec.get(k)) for k in ("top", "bot", "stir"))
        d = beam_depth(spec)
        C(_need(b >= 0.15 and h >= 0.25, f"หน้าตัด {b:.2f}×{h:.2f} ม.",
                f"หน้าตัด {b:.2f}×{h:.2f} ม. — เล็กกว่า 0.15×0.25 ม."))
        for name, bar in (("เหล็กล่าง", bot), ("เหล็กบน", top)):
            if not bar or not bar.n:
                C(Check(False, f"{name} «{spec.get('bot' if bar is bot else 'top', '')}» อ่านไม่ได้ — "
                               "เขียนแบบ 2-DB12"))
                continue
            rmin = 14.0 / bar.fy if bar is bot else 0.0     # the tension (bottom) steel
            need = rmin * b * 100 * d * 100
            have = bar.n * bar.area
            if bar is top:
                C(_need(bar.n >= 2, f"{name} {bar.n} เส้น (อย่างน้อย 2 เส้น · เหล็กยึดปลอก/รับโมเมนต์ลบ)",
                        f"{name} {bar.n} เส้น — น้อยกว่า 2 เส้น"))
                continue
            C(_need(have >= need - 1e-9 and bar.n >= 2,
                    f"{name} {have:.2f} ≥ {need:.2f} ตร.ซม. (14/fy, อย่างน้อย 2 เส้น)",
                    f"{name} {have:.2f} ตร.ซม. น้อยกว่าขั้นต่ำ {need:.2f} (14/fy) หรือน้อยกว่า 2 เส้น"))
            rho = have / (b * 100 * d * 100) if b and d > 0 else 0
            if rho > 0.04:
                C(Check(False, f"{name} {rho * 100:.1f}% — เกิน 4% ของหน้าตัด"))
        for name, bar in (("เหล็กล่าง", bot), ("เหล็กบน", top)):
            gap = beam_clear(spec, bar)
            if gap is None:
                continue
            gmin = max(0.025, bar.d / 1000.0)
            # owner 25 Dec «ตรวจสอบเหล็ก … ระยะทาบ คอบเวอร์ลิ่ง การงอ»: one layer must fit across the beam
            C(_need(gap >= gmin - 5e-4, f"ช่องว่างระหว่าง{name} {gap * 100:.1f} ≥ {gmin * 100:.1f} ซม. (ACI 318-19 25.2.1: 2.5 ซม., d)",
                    f"ช่องว่างระหว่าง{name} {gap * 100:.1f} ซม. แคบกว่า {gmin * 100:.1f} ซม. — ใช้เหล็กเส้นใหญ่ขึ้นจำนวนน้อยลง"))
        if not stir or not stir.s:
            C(Check(False, f"เหล็กปลอก «{spec.get('stir', '')}» อ่านไม่ได้ — เขียนแบบ RB6@0.15"))
        else:
            smax = min(d / 2, 0.30)
            zone, e = end_stirrups(spec)
            C(_need(stir.s <= smax + 1e-9, f"ปลอก @{spacing(stir.s)} ≤ {smax:.2f} ม. (d/2, 0.30 ม.) · "
                    f"ปลายคานช่วง 2h = {zone:.2f} ม. ใช้ @{spacing(e)}",
                    f"ปลอก @{spacing(stir.s)} ม. ห่างเกิน d/2 = {smax:.2f} ม."))
        if bot and bot.n:
            C(Check(True, f"ทาบเหล็ก {lap_length(bot):.2f} ม. · ระยะหุ้ม {COVER['beam'] * 100:.0f} ซม."))
    elif kind == "slab":
        t = float(spec.get("t", 0) or 0)
        bar = parse_bar(spec.get("bars"))
        C(_need(t >= 0.10, f"พื้นหนา {t:.2f} ม. (ไม่น้อยกว่า 0.10 ม.)", f"พื้นหนา {t:.2f} ม. — บางกว่า 0.10 ม."))
        if not bar or not bar.s:
            C(Check(False, f"เหล็กเสริม «{spec.get('bars', '')}» อ่านไม่ได้ — เขียนแบบ RB9@0.20"))
            return r
        # วสท. 3407 (course, Lessons 6–7): SR24 0.0025 · SD30 0.0020 · SD40 / wire mesh 0.0018 of b·t
        rho = 0.0025 if bar.kind == "RB" else (0.0020 if float(getattr(bar, "fy", 4000) or 4000) < 3500 else 0.0018)
        need = rho * 100 * t * 100
        have = bar.area / bar.s
        C(_need(have >= need - 1e-9, f"เหล็กเสริม {have:.2f} ≥ {need:.2f} ตร.ซม./ม. ({rho} bt)",
                f"เหล็กเสริม {have:.2f} ตร.ซม./ม. น้อยกว่าขั้นต่ำ {need:.2f} ({rho} bt)"))
        smax = min(3 * t, 0.45)
        C(_need(bar.s <= smax + 1e-9, f"ระยะเรียง {bar.s:.2f} ≤ {smax:.2f} ม. (3t, 0.45 ม.)",
                f"ระยะเรียง {bar.s:.2f} ม. ห่างเกิน {smax:.2f} ม."))
        sc = crack_smax(bar, slab_cover(spec))
        C(_need(bar.s <= sc + 1e-9, f"ระยะเรียง {bar.s:.2f} ≤ {sc:.2f} ม. (คุมรอยร้าว ACI 318 24.3.2)",
                f"ระยะเรียง {bar.s:.2f} ม. ห่างเกิน {sc:.2f} ม. — รอยร้าวกว้าง (ACI 318 24.3.2)"))
    return r


def suggest(spec: dict) -> dict:
    """The smallest change to a mark's bars that passes the checks it
    fails on steel: one more bar (beams, columns) or a closer spacing
    (footings, slabs). The member's size is left as the designer set it."""
    out = dict(spec)
    kind = spec.get("kind")
    for _round in range(12):
        res = check("?", out)
        bad = " ".join(c.text for c in res.checks if not c.ok)
        if not bad:
            break
        if kind == "beam" and "ช่องว่างระหว่าง" in bad:
            key = "bot" if "ช่องว่างระหว่างเหล็กล่าง" in bad and "แคบกว่า" in bad.split("ช่องว่างระหว่างเหล็กล่าง", 1)[1][:40] else "top"
            # the same area in fewer, bigger bars that fit one row — ≤ DB20 (owner 9 Dec, the fix-to-pass rule
            # BEAM_BAR_MAX); none fits → the beam 5 cm wider, the bars kept
            b_ = parse_bar(out.get(key))
            if not b_:
                break
            pick = None
            for dd in [x for x in SIZES["DB"] if b_.d < x <= BEAM_BAR_MAX]:
                n_ = max(2, math.ceil(b_.n * b_.d ** 2 / dd ** 2 - 1e-9))
                cand = parse_bar(f"{n_}-DB{dd}")
                if beam_clear(out, cand) >= max(0.025, dd / 1000.0) - 5e-4:
                    pick = f"{n_}-DB{dd}"
                    break
            bw_, hh_ = float(out.get("b", 0.2) or 0.2), float(out.get("h", 0.4) or 0.4)
            # as wide as the fix may make it (wanic_advice.beam_limits: half the depth, 0.20–0.40 m,
            # never less than the beam already is) — past that, the bigger bars as before (a large building's
            # 0.75 m ground beam is not made 0.90 m wide for DB20, DPT-383)
            b_max = min(max(0.20, round(hh_ / 2 / 0.05) * 0.05, bw_), max(0.40, bw_))
            if pick:
                out[key] = pick
            elif bw_ + 0.05 <= b_max + 1e-9:
                out["b"] = round(bw_ + 0.05, 2)
            else:
                nxt = next((dd for dd in SIZES["DB"] if dd > b_.d), None)
                if not nxt:
                    break
                out[key] = f"{max(2, math.ceil(b_.n * b_.d ** 2 / nxt ** 2 - 1e-9))}-DB{nxt}"
        elif kind == "beam" and "เหล็กล่าง" in bad:
            b_ = parse_bar(out.get("bot"))
            if not b_:
                break
            out["bot"] = f"{max(b_.n, 1) + 1}-{b_.kind}{b_.d}"
        elif kind == "beam" and "เหล็กบน" in bad:
            b_ = parse_bar(out.get("top"))
            out["top"] = f"2-{b_.kind}{b_.d}" if b_ else "2-DB12"
        elif kind == "beam" and "ปลอก" in bad:
            st = parse_bar(out.get("stir"))
            if not st or st.s <= 0.05:
                break
            out["stir"] = f"{st.kind}{st.d}@{st.s - 0.025:.3f}".rstrip("0")
        elif kind in ("stump", "column") and "ปลอก Ø" in bad and "เล็กไป" in bad:
            # the tie too thin for the main bars (ACI 7.10.5): the tie size it asks for, the spacing kept
            m = parse_bar(out.get("main"))
            st = parse_bar(out.get("tie"))
            dt = 6 if not m or m.d <= 20 else 9 if m.d <= 32 else 12
            kind_t = "RB" if dt <= 9 else "DB"
            out["tie"] = f"{kind_t}{dt}@{(st.s if st and st.s else 0.15):.3f}".rstrip("0")
        elif kind in ("stump", "column") and "แน่นไป" in bad:
            # bars too close (< 1.5 db / 4 cm): the same area in fewer, bigger bars — never more bars
            # (9 Dec: «one more bar» here grew a 25×25 stump to 40-DB28); none fits → the section 5 cm bigger
            m = parse_bar(out.get("main"))
            if not m:
                break
            bb, hh = float(out.get("b", 0.2) or 0.2), float(out.get("h", 0.2) or 0.2)
            tie_ = parse_bar(out.get("tie"))
            cv_ = cover_of(out, kind)
            area = m.n * m.area
            pick = None
            for d_ in [x for x in SIZES["DB"] if m.d < x <= 25]:          # house columns: ≤ DB25
                a_ = math.pi * (d_ / 10) ** 2 / 4
                n_ = max(4, math.ceil(area / a_ / 4 - 1e-9) * 4)
                cand = parse_bar(f"{n_}-DB{d_}")
                gap, gmin = col_clear(bb, hh, cand, tie_.d if tie_ else 6, cv_)
                if gap >= gmin - 5e-4:
                    pick = f"{n_}-{m.kind}{d_}"
                    break
            if pick:
                out["main"] = pick
            else:
                out["b"], out["h"] = round(bb + 0.05, 2), round(hh + 0.05, 2)
        elif kind in ("stump", "column") and "เหล็กยืน" in bad:
            m = parse_bar(out.get("main"))
            if not m:
                break
            bb, hh = float(out.get("b", 0.2) or 0.2), float(out.get("h", 0.2) or 0.2)
            if m.n and m.n * m.area > 0.08 * bb * hh * 1e4:   # over 8 %: a bigger section, never more bars
                out["b"], out["h"] = round(bb + 0.05, 2), round(hh + 0.05, 2)
                continue
            n = m.n + 2 if m.n >= 4 else 4
            out["main"] = f"{n}-{m.kind}{max(m.d, 12)}"
        elif kind in ("stump", "column") and "ปลอก" in bad:
            st = parse_bar(out.get("tie"))
            if not st or st.s <= 0.05:
                break
            out["tie"] = f"{st.kind}{st.d}@{st.s - 0.025:.3f}".rstrip("0")
        elif kind in ("footing", "slab") and ("เหล็ก" in bad or "ระยะเรียง" in bad):
            b_ = parse_bar(out.get("bars"))
            if not b_:
                break
            if b_.s - 0.025 < 0.10 - 1e-9:            # too close: the next bar size instead
                bigger = [d_ for d_ in SIZES[b_.kind] if d_ > b_.d]
                if not bigger:
                    break
                out["bars"] = f"{b_.kind}{bigger[0]}@0.20"
            else:
                out["bars"] = f"{b_.kind}{b_.d}@{b_.s - 0.025:.3f}".rstrip("0")
        else:
            break
    return out


def check_library(lib: dict) -> dict:
    return {m: check(m, spec) for m, spec in lib.items()}


# ---- take-off -------------------------------------------------------------------------

def _add(out, bar: Bar, metres: float) -> None:
    if bar is None or metres <= 0:
        return
    key = f"{bar.kind}{bar.d}"
    rec = out.setdefault(key, {"grade": GRADE[bar.kind], "m": 0.0, "kg": 0.0})
    rec["m"] += metres
    rec["kg"] += metres * bar.kg_m


def _mesh(out, bar, a, b, cover):
    """A two-way mat over a×b: bars both ways at the spacing, with hooks."""
    if not bar or not bar.s:
        return
    hook = 12 * bar.d / 1000.0
    na = int(math.floor(max(b - 2 * cover, 0) / bar.s)) + 1
    nb = int(math.floor(max(a - 2 * cover, 0) / bar.s)) + 1
    _add(out, bar, na * (a - 2 * cover + 2 * hook) + nb * (b - 2 * cover + 2 * hook))


def takeoff(E) -> dict:
    """{"bars": {"DB12": {"grade", "m", "kg"}…}, "concrete": {kind: m³},
    "by_mark": {mark: {"n", "concrete", "kg"}}, "kg", "wire"} for the
    elements of :func:`core.wanic_building.elements` — the structure's
    reinforcement, waste included."""
    lib = E["lib"]
    bars: dict = {}
    conc: dict = {}
    marks: dict = {}

    def mark_rec(m):
        return marks.setdefault(m, {"n": 0, "concrete": 0.0, "kg": 0.0})

    def run(m, fn):
        before = sum(v["kg"] for v in bars.values())
        fn()
        mark_rec(m)["kg"] += sum(v["kg"] for v in bars.values()) - before

    for f in E["footings"]:
        sp = lib.get(f["mark"], {})
        w, l, t = (float(sp.get(k, 0) or 0) for k in ("w", "l", "t"))
        mark_rec(f["mark"])["n"] += 1
        mark_rec(f["mark"])["concrete"] += w * l * t
        conc["footing"] = conc.get("footing", 0.0) + w * l * t
        run(f["mark"], lambda sp=sp, w=w, l=l: _mesh(bars, parse_bar(sp.get("bars")), w, l,
                                                    COVER["footing"]))
    for kind, items in (("stump", E["stumps"]), ("column", E["columns"])):
        for c in items:
            sp = lib.get(c["mark"], {})
            b, h = float(sp.get("b", 0) or 0), float(sp.get("h", 0) or 0)
            L = abs(float(c["z1"]) - float(c["z0"]))
            mark_rec(c["mark"])["n"] += 1
            mark_rec(c["mark"])["concrete"] += b * h * L
            conc[kind] = conc.get(kind, 0.0) + b * h * L

            def col(sp=sp, b=b, h=h, L=L, kind=kind):
                main, tie = parse_bar(sp.get("main")), parse_bar(sp.get("tie"))
                if main and main.n:
                    _add(bars, main, main.n * (L + lap_length(main) + (foot_leg(main) if kind == "stump" else 0.0)))
                if tie and tie.s:
                    cv = cover_of(sp, kind)
                    per = 2 * (b + h - 4 * cv) + 2 * 0.10            # with 135° hooks
                    per += sum(math.dist(a_, b2_) + 2 * stirrup_hook(tie)    # the cross ties
                               for a_, b2_ in column_cross_ties(b, h, cv, main))
                    _add(bars, tie, (int(L / tie.s) + 1) * per)
            run(c["mark"], col)
    for e in E["beams"]:
        sp = lib.get(e["mark"], {})
        b, h = float(sp.get("b", 0) or 0), float(sp.get("h", 0) or 0)
        L = math.dist(e["p0"], e["p1"])
        mark_rec(e["mark"])["n"] += 1
        mark_rec(e["mark"])["concrete"] += b * h * L
        conc["beam"] = conc.get("beam", 0.0) + b * h * L

        def beam(sp=sp, b=b, h=h, L=L):
            for k in ("top", "bot"):
                bar = parse_bar(sp.get(k))
                if bar and bar.n:
                    _add(bars, bar, bar.n * (L + 2 * beam_end_leg(bar, h, k == "top")))
            st = parse_bar(sp.get("stir"))
            if st and st.s:
                cv = COVER["beam"]
                _add(bars, st, (int(L / st.s) + 1) * (2 * (b + h - 4 * cv) + 0.20))
        run(e["mark"], beam)
    for s_ in E["slabs"]:
        sp = lib.get(s_["mark"], {})
        rm = s_["room"]
        a, b_, t = float(rm["w"]), float(rm["d"]), float(sp.get("t", 0) or 0)
        from core import wanic_building as B_
        if B_.is_precast(sp):
            t = float(sp.get("topping") or 0.05)         # only the topping is cast here
        mark_rec(s_["mark"])["n"] += 1
        mark_rec(s_["mark"])["concrete"] += a * b_ * t
        conc["slab"] = conc.get("slab", 0.0) + a * b_ * t
        run(s_["mark"], lambda sp=sp, a=a, b_=b_: _mesh(bars, parse_bar(sp.get("bars")), a, b_,
                                                       slab_cover(sp, s_.get("room"))))
        if B_.is_precast(sp) and sp.get("dowel"):
            # เหล็กหนวดกุ้ง (owner, 1 Dec): along the beams round the planks, into the beam and lapped over
            dw = parse_bar(sp.get("dowel"))
            if dw and dw.s:
                cnt = 2 * (mesh_count(a, dw.s, 0.05) + mesh_count(b_, dw.s, 0.05))
                run(s_["mark"], lambda dw=dw, cnt=cnt, sp=sp: _add(bars, dw, cnt * float(sp.get("dowel_L") or 1.50)))
    if E.get("_data") is not None:                                     # คานอิสระ / คานยื่น: as a normal beam's
        from core import wanic_free as FR_
        for pc in FR_.beam_bar_pieces(E["_data"]):
            run(pc["mark"], lambda pc=pc: _add(bars, pc["bar"], pc["length"] * pc["count"]))
    for bb in slab_bent_bars(E):                                       # เหล็กคอม้า: instead of straight bars
        cv_ = slab_cover(lib.get(bb["sl"]["mark"], {}), bb["sl"].get("room"))
        straight = bb["L"] - 2 * cv_ + 2 * hook_90(bb["bar"])
        run(bb["sl"]["mark"], lambda bb=bb, straight=straight: _add(bars, bb["bar"], bb["nb"] * (bb["len"] - straight)))
    for sl, _e, _n, Lin, hooked, bar, cnt in slab_top_pieces(E):      # เหล็กบนพื้นเหนือคาน
        bw_ = float(lib.get("B1", {}).get("b", 0.2))
        piece = Lin + bw_ / 2 + (hook_90(bar) if hooked else 0.0)
        run(sl["mark"], lambda bar=bar, cnt=cnt, piece=piece: _add(bars, bar, cnt * piece))
    for v in bars.values():
        v["m"] *= 1 + WASTE
        v["kg"] *= 1 + WASTE
    for v in marks.values():
        v["kg"] *= 1 + WASTE
    kg = sum(v["kg"] for v in bars.values())
    return {"bars": dict(sorted(bars.items(), key=lambda kv: (kv[0][:2], int(kv[0][2:])))),
            "concrete": conc, "by_mark": marks, "kg": kg,
            "wire": kg / 1000.0 * TIE_WIRE_KG_PER_T}


def grid_axes(E) -> tuple[list, list]:
    """The grid lines of the plan: the distinct x and y of its columns."""
    xs = sorted({round(c["x"], 3) for c in E["columns"] + E["stumps"]})
    ys = sorted({round(c["y"], 3) for c in E["columns"] + E["stumps"]})
    return xs, ys


def axis_names(n: int, letters: bool) -> list[str]:
    if not letters:
        return [str(i + 1) for i in range(n)]
    out = []
    for i in range(n):
        s, k = "", i
        while True:
            s = chr(65 + k % 26) + s
            k = k // 26 - 1
            if k < 0:
                break
        out.append(s)
    return out


def report_xlsx(E, path) -> None:
    """สรุปโครงสร้าง คสล.: the checks of every mark, the members by mark
    and the reinforcement by bar size — written with the program's own
    .xlsx writer (the one the BOQ uses), no extra library needed."""
    from pathlib import Path
    from core import wanic_building as B
    from core.wanic_takeoff import _Sheet, _xlsx
    lib = E["lib"]
    s1 = _Sheet("ตรวจเหล็กเสริม", landscape=True)
    s1.widths = [10, 14, 60, 12, 90]
    s1.add(["เบอร์", "ชนิด", "ขนาด / เหล็กเสริม", "ผล", "รายละเอียด"], style=3)
    for mark in sorted(lib):
        sp = lib[mark]
        res = check(mark, sp)
        fields = ", ".join(f"{th} {sp.get(k, '')}" for k, th in B.LIB_FIELDS.get(sp.get("kind"), [])
                           if k in sp)
        s1.add([mark, B.LIB_KINDS.get(sp.get("kind"), sp.get("kind")), fields,
                "ผ่าน" if res.ok else "ตรวจสอบ", " · ".join(res.lines())])
    T = takeoff(E)
    s2 = _Sheet("ปริมาณตามเบอร์", landscape=False)
    s2.widths = [10, 14, 10, 18, 18]
    s2.add(["เบอร์", "ชนิด", "จำนวน", "คอนกรีต (ลบ.ม.)", "เหล็กเสริม (กก.)"], style=3)
    for mark, v in sorted(T["by_mark"].items()):
        s2.add([mark, B.LIB_KINDS.get(lib.get(mark, {}).get("kind"), ""), v["n"],
                round(v["concrete"], 3), round(v["kg"], 2)])
    s3 = _Sheet("เหล็กเสริมตามขนาด", landscape=False)
    s3.widths = [16, 14, 16, 16]
    s3.add(["ขนาด", "ชั้นคุณภาพ", "ความยาว (ม.)", "น้ำหนัก (กก.)"], style=3)
    for key, v in T["bars"].items():
        s3.add([key, v["grade"], round(v["m"], 1), round(v["kg"], 2)])
    s3.add(["รวม", "", "", round(T["kg"], 2)])
    s3.add(["ลวดผูกเหล็ก", "", "", round(T["wire"], 2)])
    s3.add([f"รวมเผื่อเศษ {int(WASTE * 100)}% แล้ว · ลวดผูก {TIE_WIRE_KG_PER_T:g} กก./ตัน", "", "", ""])
    Path(path).write_bytes(_xlsx([s1, s2, s3]))


# ---- โหมดกริด: the plan from the grid ----------------------------------------------------

def parse_spacings(text: str) -> list:
    """"4, 4, 3.5" or "3@4, 3.5" → [4.0, 4.0, 4.0, 3.5]."""
    out = []
    for tok in str(text).replace(";", ",").replace(" ", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "@" in tok:
            n, v = tok.split("@", 1)
            out += [float(v)] * int(n)
        else:
            out.append(float(tok))
    if not out or any(v <= 0 for v in out):
        raise ValueError("ระยะกริดต้องเป็นตัวเลขมากกว่า 0 เช่น 4, 4, 3.5 หรือ 3@4")
    return out


def grid_rooms(sx: list, sy: list, omit=(), start_id: int = 1, names=None) -> list:
    """A room per grid bay (bay names "1-2/A-B"), less the ``omit`` bays
    [(i, j)] — so the columns fall on the grid intersections."""
    xs = [0.0]
    for v in sx:
        xs.append(xs[-1] + v)
    ys = [0.0]
    for v in sy:
        ys.append(ys[-1] + v)
    nx, ny = axis_names(len(xs), False), axis_names(len(ys), True)
    omit = {tuple(o) for o in omit}
    rooms, k = [], start_id
    for j in range(len(sy)):
        for i in range(len(sx)):
            if (i, j) in omit:
                continue
            nm = (names or {}).get((i, j)) or f"ช่อง {nx[i]}-{nx[i + 1]}/{ny[j]}-{ny[j + 1]}"
            rooms.append({"id": f"r{k}", "name": nm, "x": round(xs[i], 4), "y": round(ys[j], 4),
                          "w": round(sx[i], 4), "d": round(sy[j], 4)})
            k += 1
    return rooms


def apply_grid(data: dict, sx: list, sy: list, floors: int, omit=(), omit_upper=None,
               inner_walls: bool = True) -> dict:
    """The building's floors rebuilt from the grid (``floors`` storeys);
    the grid is kept in data["grid"] to edit later. Openings and stairs of
    the replaced floors are dropped (their walls are new)."""
    from core import wanic_building as B
    floors = max(1, int(floors))
    out = []
    k = 1
    for f in range(floors):
        om = omit if (f == 0 or omit_upper is None) else omit_upper
        rooms = grid_rooms(sx, sy, om, k)
        k += len(rooms)
        fl = B.new_floor() if hasattr(B, "new_floor") else {"rooms": [], "openings": [], "stairs": [], "fixtures": []}
        fl["rooms"] = rooms
        out.append(fl)
    data["floors"] = out
    data.setdefault("settings", {})["inner_walls"] = bool(inner_walls)
    data["grid"] = {"x": list(sx), "y": list(sy), "floors": floors, "omit": [list(o) for o in omit],
                    "inner_walls": bool(inner_walls)}
    return data
