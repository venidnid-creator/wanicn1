"""ตัวหนังสือไม่ล้นกรอบ (owner 27 Dec: M-01 notes «EXHAUST AIR GRILL …» ran past the frame on the left)."""
from core import wanic_drawings as D
from core import wanic_house_gallery as G

LO = D.MARGIN
TB = D.PAPER[0] - D.MARGIN - D.TB_W


def _out(sheets):
    bad = []
    for s in sheets:
        for it in s.items:
            if it[0] != "text":
                continue
            (x, y), t, h, al = it[1], it[2], it[3], it[4]
            if not (D.MARGIN + 3 <= y <= D.PAPER[1] - D.MARGIN - 3) or x >= TB - 0.5:
                continue
            w = D._text_span(t, h)
            left = x - w if al == "right" else (x - w / 2 if al == "center" else x)
            if left < LO or left + w > TB + 0.5:
                bad.append((s.code, t))
    return bad


def test_a_note_past_the_frame_moves_in_with_its_leader():
    sh = D.Sheet("M-01", "t")
    sh.line((60.0, 150.0), (14.0, 150.6), "text", 0.13)
    sh.text((13.2, 150.0), "EXHAUST AIR GRILL W/INS 6\"x6\"", 1.8, "right")
    sh.text((13.2, 146.0), "CEILING FAN", 1.8, "right")
    assert _out([sh])
    assert D.keep_inside(sh) == 2
    assert not _out([sh])
    x_new = sh.items[1][1][0]
    assert sh.items[2][1][0] == x_new                       # the column moves as one
    assert abs(sh.items[0][1][2] - (14.0 + x_new - 13.2)) < 1e-9   # the leader's end with it


def test_a_mirrored_plan_keeps_every_note_on_the_paper():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    W = max(float(r["x"]) + float(r["w"]) for f in d["floors"] for r in f["rooms"])
    for f in d["floors"]:
        for r in f["rooms"]:
            r["x"] = round(W - float(r["x"]) - float(r["w"]), 3)
        for o in f.get("openings") or []:
            o["x"] = round(W - float(o["x"]), 3)
        for fx in f.get("fixtures") or []:
            if "x" in fx:
                fx["x"] = round(W - float(fx["x"]), 3)
    assert not _out(D.build_set(d, {"project": "x"}, ["A", "SN", "EE", "M"]))
