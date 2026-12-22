"""The shortest vertical curve by the stopping sight distance (ข้อ 64).

The table is the «Min. LVC. (based on stopping sight distance)» table of the owner's highway design
workbook (design.xls, sheet VER: กรมทางหลวง / โยธา / รพช.): the least curve length in metres for the
difference in grades A (%, rows 0.3–24) and the design speed (columns 40–90 km/h), sag and crest apart.
A grade difference or a speed between two rows/columns takes the next larger one (on the safe side).
"""
from __future__ import annotations

SOURCE = "ตาราง Min. LVC (ระยะมองเห็นหยุดรถ) แผ่น VER ของแฟ้มออกแบบทางที่เจ้าของส่งมา"
SPEEDS = (40, 50, 60, 70, 80, 90)
GRADES = (0.3,) + tuple(float(a) for a in range(1, 25))
SAG = (
    (50, 50, 50, 50, 50, 50), (50, 50, 50, 50, 50, 50), (50, 50, 50, 50, 50, 70), (50, 50, 50, 60, 80, 80),
    (50, 50, 60, 80, 100, 130), (50, 60, 80, 100, 130, 160), (50, 70, 90, 120, 150, 190),
    (50, 70, 110, 140, 180, 220), (60, 80, 120, 160, 200, 250), (60, 90, 140, 180, 230, 280),
    (70, 100, 150, 200, 260, 310), (80, 110, 170, 220, 280, 340), (80, 120, 180, 240, 310, 370),
    (90, 130, 190, 260, 330, 400), (100, 140, 210, 280, 360, 430), (100, 150, 220, 300, 380, 460),
    (110, 160, 240, 320, 410, 490), (120, 170, 250, 340, 430, 520), (120, 180, 260, 360, 460, 550),
    (130, 190, 280, 380, 480, 580), (130, 200, 290, 400, 510, 610), (140, 210, 310, 420, 530, 650),
    (150, 220, 320, 440, 560, 680), (150, 230, 340, 460, 580, 710), (160, 240, 350, 480, 610, 740),
)
CREST = (
    (50, 50, 50, 50, 50, 50), (50, 50, 50, 50, 50, 50), (50, 50, 50, 50, 70, 100), (50, 50, 50, 70, 100, 140),
    (50, 50, 60, 90, 130, 190), (50, 50, 70, 110, 160, 230), (50, 60, 80, 130, 170, 280),
    (50, 60, 90, 150, 220, 334), (50, 70, 110, 170, 250, 370), (50, 80, 120, 190, 280, 420),
    (50, 90, 130, 210, 310, 460), (60, 100, 150, 230, 340, 510), (60, 110, 160, 260, 370, 560),
    (70, 120, 170, 280, 410, 600), (70, 120, 190, 300, 440, 650), (80, 130, 200, 320, 470, 690),
    (80, 140, 210, 340, 500, 740), (80, 150, 220, 360, 530, 790), (90, 160, 240, 380, 560, 830),
    (90, 160, 250, 400, 590, 880), (100, 170, 260, 430, 620, 920), (100, 180, 280, 450, 650, 970),
    (110, 190, 290, 470, 680, 1020), (110, 200, 300, 490, 720, 1060), (120, 210, 320, 510, 750, 1110),
)


def min_length(g1: float, g2: float, speed: float):
    """The least vertical-curve length (m) between grades ``g1`` → ``g2`` (%) at ``speed`` km/h, or None
    when the table does not reach (A over 24 % or a speed over 90 km/h)."""
    A = abs(float(g2) - float(g1))
    V = float(speed or 0)
    if A <= 1e-9 or V <= 0 or V > SPEEDS[-1] + 1e-9:
        return None
    row = next((k for k, a in enumerate(GRADES) if A <= a + 1e-9), None)
    if row is None:
        return None
    col = next(k for k, s in enumerate(SPEEDS) if V <= s + 1e-9)
    crest = float(g2) < float(g1)                  # the grade falls through the PVI: a crest
    return float((CREST if crest else SAG)[row][col])


def check(curves, speed: float) -> list:
    """[(PVI station, kind, length, least length, A %)] of the vertical curves shorter than the table —
    ``curves`` carry ``s``, ``length``, ``g1``, ``g2`` (grades in %, as core.road.profile.VerticalCurve)."""
    out = []
    for c in curves or []:
        g1, g2 = float(getattr(c, "g1", 0.0)), float(getattr(c, "g2", 0.0))
        need = min_length(g1, g2, speed)
        L = float(getattr(c, "length", 0.0) or 0.0)
        if need and L < need - 1e-6:
            kind = "โค้งยอด (crest)" if g2 < g1 else "โค้งท้องกระทะ (sag)"
            out.append((float(getattr(c, "s", 0.0)), kind, L, need, abs(g2 - g1)))
    return out
