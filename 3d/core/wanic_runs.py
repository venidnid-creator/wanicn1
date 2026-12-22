"""แนวท่อและสายตามแบบ (owner, 3 Dec — item 3 of the PDF import: «ท่อและแนวสายไฟ»).

The runs traced over the drawing's sanitary (SN) and electrical (EE) sheets — floor by floor, ``data["floors"][k]
["runs"] = [{"type", "pts": [[x, y], …]}]`` — are the job's own pipes and conduits: a kind traced replaces, in the
model and in the BOQ, what the program would have routed for it by itself; a kind not traced stays automatic.

Where they lie: the water pipes under the floor they serve (ใต้พื้น ใต้คาน), the conduits under its ceiling.
"""
from __future__ import annotations

import math

#: kind → (Thai name for the BOQ, Ø mm drawn, colour, the drop to each point it serves (m), where)
RUN_TYPES = {
    "supply": ("ท่อประปา PVC ชั้น 13.5 Ø ½\"", 20.0, (0.16, 0.42, 0.82), 0.6, "under"),
    "drain": ("ท่อน้ำทิ้ง PVC ชั้น 8.5 Ø 2\"", 55.0, (0.62, 0.63, 0.64), 0.5, "under"),
    "soil": ("ท่อโสโครก PVC ชั้น 8.5 Ø 4\"", 100.0, (0.50, 0.51, 0.52), 0.5, "under"),
    "vent": ("ท่ออากาศ PVC Ø 1½\"", 40.0, (0.70, 0.71, 0.72), 0.0, "under"),
    "conduit": ("ท่อร้อยสายไฟ EMT ½\" (เดินลอย ยึดกิ๊บ)", 18.0, (0.70, 0.72, 0.75), 1.2, "ceiling"),
}
LABEL = {"supply": "ท่อประปา", "drain": "ท่อน้ำทิ้ง", "soil": "ท่อโสโครก", "vent": "ท่ออากาศ",
         "conduit": "ท่อร้อยสายไฟ"}


def runs_of(data) -> list:
    """[(floor, run)] of the whole building."""
    out = []
    for k, f in enumerate((data or {}).get("floors") or []):
        for r in f.get("runs") or []:
            if r.get("type") in RUN_TYPES and len(r.get("pts") or []) >= 2:
                out.append((k, r))
    return out


def traced(data) -> set:
    """The kinds traced anywhere in the building."""
    return {r["type"] for _k, r in runs_of(data)}


def plan_length(pts) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def lengths(data) -> dict:
    """{kind: metres along the plan}."""
    out: dict = {}
    for _k, r in runs_of(data):
        out[r["type"]] = out.get(r["type"], 0.0) + plan_length(r["pts"])
    return out


def _z(E, k, where, D):
    from core import wanic_building as B
    H = E["H"]
    if where == "ceiling":
        rm = (E["floors"][k]["rooms"] or [None])[0]
        zc = B.soffit_z(E, rm, k) if rm is not None else (k + 1) * H - 0.45
        return zc - 0.05
    gb = float(E["settings"].get("gb_h", 0.4) or 0.4)
    return k * H - (gb + 0.06 + D / 2000.0)                    # under the beams of the floor it serves


def members(data, E=None) -> list:
    """3-D: one group per kind and floor, each run as round-ish boxes along its path at its own level."""
    from core import wanic_building as B
    E = E or B.elements(data)
    groups: dict = {}
    for k, r in runs_of(data):
        groups.setdefault((r["type"], k), []).append(r)
    out = []
    for (kind, k), rs in sorted(groups.items()):
        name, D, color, _drop, where = RUN_TYPES[kind]
        z = _z(E, k, where, D)
        h = max(D / 2000.0, 0.008)
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        L = 0.0
        for r in rs:
            for a, b in zip(r["pts"], r["pts"][1:]):
                Ls = math.dist(a, b)
                if Ls < 1e-6:
                    continue
                u = ((b[0] - a[0]) / Ls, (b[1] - a[1]) / Ls)
                bx.p0, bx.u, bx.n = (a[0], a[1]), u, (-u[1], u[0])     # along the piece, any direction
                bx.box(-h, Ls + h, -h, h, z - h, z + h, {"color": color})
                L += Ls
        g = bx.group(f"{name} ตามแบบ · ชั้น {k + 1} · {L:.1f} ม.", "structure", f"run_{kind}", LABEL[kind],
                     "IfcPipeSegment" if kind != "conduit" else "IfcCableCarrierSegment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [["ชนิด", name], ["ที่มา", "แนวตามแบบงานระบบ (ลากบนแบบ PDF)"],
                                        ["ระดับ", f"{z:+.2f} ม."], ["ยาว (แนวราบ)", f"{L:.2f} ม."],
                                        ["รายการ BOQ", "หมวด 12 งานไฟฟ้า" if kind == "conduit" else "หมวด 11 งานสุขาภิบาล"]]
            out.append((g, f"run_{kind}"))
    return out
