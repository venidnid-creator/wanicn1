"""One-slope roof over an L / T plan (owner 27 Dec): every part lays its rafters on the same lines, so a rafter
runs on in line from the house into the next part — no second rafter a few cm off the first, no short one alone."""
from core import wanic_building as B
from core import wanic_house_gallery as G


def _close_overlaps(R, tol=0.25):
    bad = 0
    for i, (a, b) in enumerate(R):
        for c, e in R[i + 1:]:
            for ax, al in ((0, 1), (1, 0)):
                if abs(a[ax] - b[ax]) < 1e-3 and abs(c[ax] - e[ax]) < 1e-3 and 0.005 < abs(a[ax] - c[ax]) < tol:
                    lo = max(min(a[al], b[al]), min(c[al], e[al]))
                    hi = min(max(a[al], b[al]), max(c[al], e[al]))
                    if hi - lo > -0.05:
                        bad += 1
    return bad


def test_no_doubled_rafters_where_the_parts_meet():
    for code in ("WANICNSURVEY-HIP-1-020", "WANICNSURVEY-HIP-1-022", "WANICNSURVEY-HIP-1-026"):
        d = G.house_data(code)
        d["settings"]["roof"] = "shed"
        L = B.roof_lines(d)
        assert len(L["rects"]) > 1
        assert _close_overlaps(L["rafter"]) == 0, code


def test_the_spacing_moves_the_rafters_of_every_part():
    d = G.house_data("WANICNSURVEY-HIP-1-020")
    d["settings"]["roof"] = "shed"
    n = {}
    for sp in (1.2, 0.6):
        d["settings"]["rafter_sp"] = sp
        n[sp] = len(B.roof_lines(d)["rafter"])
    assert n[0.6] > n[1.2]


def test_the_purlin_spacing_moves_the_purlins():
    d = G.house_data("WANICNSURVEY-HIP-1-020")
    d["settings"]["roof"] = "shed"
    n = {}
    for sp in (1.2, 0.5):
        d["settings"]["purlin_sp"] = sp
        n[sp] = len(B.roof_lines(d)["purlin"])
    assert n[0.5] > n[1.2]
