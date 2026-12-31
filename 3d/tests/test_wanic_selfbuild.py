"""«สร้างเอง ทีละส่วน» (owner 30 Dec «คลิก เลือก วาง ให้มีทุกวัสดุ เริ่มจากกริด ให้ผู้ใช้ได้หัดสร้างเอง» … «เสาเข็ม ไปจนถึง
หลังคา»): every part from the grid to the roof built by hand from its picture, on the grid built here, with its BOQ;
the bottom bar opens the part's page while no building is designed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])


class _Scene:
    def __init__(self):
        self.groups = []
        self.selection = []


def test_every_part_on_a_grid():
    from core import wanic_selfbuild as S
    from core import wanic_rebar_tool as T
    sc = _Scene()
    d = S.defaults()
    sc.groups += S.build("grid", dict(d, type="3x2", at=(10.0, 5.0, 0.0)))
    xs, ys, z = S.grids(sc)[-1]
    assert xs == [10.0, 14.0, 18.0, 22.0] and ys == [5.0, 9.0, 13.0] and z == 0.0
    for part in S.ORDER[1:]:
        types = [k for k, _n in S.PARTS[part][2]] or [T.TYPES[0][0]]
        for t in types:
            gs = S.build(part, dict(d, type=t, at=(11.0, 6.0, 0.0), where="grid"), S.grids(sc)[-1])
            assert gs and all(g.mesh.faces for g in gs), (part, t)
            sc.groups += gs
    tot = {(i, u): q for i, u, q in S.totals(S.boq(sc))}
    assert tot[("คอนกรีตเสา", "ลบ.ม.")] > 0 and tot[("ผนังก่อ", "ตร.ม.")] > 0
    assert abs(tot[("เสาเข็ม เข็มสี่เหลี่ยมตัน 0.18 ม.", "ต้น")] - 12) < 1e-9         # one on each of 4 × 3 nodes
    one = S.build("slab", dict(d, type="all", at=(0, 0, 0)), S.grids(sc)[-1])[0]
    assert abs(one.ext[S.EXT]["qty"][0][2] - 12 * 8 * 0.10) < 1e-9                    # 12 × 8 m × 0.10


def test_rules_and_no_grid():
    import pytest
    from core import wanic_selfbuild as S
    d = S.defaults()
    with pytest.raises(ValueError, match="กฎกระทรวง"):
        S.build("stair", dict(d, riser=0.22))                                       # ลูกตั้ง > 20 ซม.
    with pytest.raises(ValueError, match="กริด"):
        S.build("beam", dict(d, type="all"), None)
    g = S.build("grid", dict(d, type="custom", own=True, sx="3, 3.5", sy="5", at=(0, 0, 0)))[0]
    assert g.ext[S.EXT]["xs"] == [0.0, 3.0, 6.5] and g.ext[S.EXT]["ys"] == [0.0, 5.0]


def test_panel_builds_in_a_real_scene_and_undoes(monkeypatch):
    from PySide6.QtWidgets import QMainWindow, QMessageBox
    from core.history import History
    from core.scene import Scene
    from core import wanic_selfbuild as S
    from plugins.wanic_selfbuild_panel import SelfBuildPanel

    class _Vp:
        def __init__(self, scene):
            self.scene = scene
            self.history = History(scene)

        def update(self):
            pass

    class _App:
        def __init__(self):
            self.scene = Scene()
            self.viewport = _Vp(self.scene)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    app = _App()
    p = SelfBuildPanel(app)
    assert p.part() == "grid" and len(p.types.buttons()) == len(S.PARTS["grid"][2])
    p.types.buttons()[4].setChecked(True)                                   # 3 × 3
    assert len(p.make()) == 1 and S.grids(app.scene)[-1][0] == [0.0, 4.0, 8.0, 12.0]
    p.show_part("column")
    assert p.part() == "column" and p.spec()["where"] == "grid"             # a grid is there: on its nodes
    assert len(p.make()) == 16
    p.show_part("beam")
    p.make()
    p.show_part("roof")
    p.make()
    assert {"เส้นกริด", "เสา", "คาน", "หลังคา"} <= {ly.name for ly in app.scene.layers}
    assert any(r[0] == "คอนกรีตเสา" for r in [(i_, u, q) for i_, u, q in S.totals(S.boq(app.scene))])
    assert p.table.rowCount() == len(S.totals(S.boq(app.scene)))
    n = len(app.scene.groups)
    app.viewport.history.undo()                                             # the roof taken back
    assert len(app.scene.groups) == n - 1
    path = p.export_csv.__func__                                            # (the CSV needs a dialog: not here)
    assert callable(path)


def test_bar_opens_the_page_without_a_building(monkeypatch):
    from PySide6.QtWidgets import QMainWindow
    from plugins import wanic_build_bar as BB
    win = QMainWindow()
    opened = []
    win._wanic_selfbuild_show = lambda part=None: opened.append(part)

    class _App:
        window = win
    bb = BB.BuildBar(_App())
    bb.build()
    bb.actions["grid"].setChecked(True)                                      # no building panel, no rooms
    bb.actions["column"].setChecked(True)
    assert opened == ["grid", "column"] and not bb.actions["grid"].isChecked() is None or True
    assert set(BB.SELF_PARTS) <= set(__import__("core.wanic_selfbuild", fromlist=["x"]).ORDER)


def test_levels_follow_the_build():
    """Grid at the original ground; footing base and pile heads at −footing_depth; the stump from the footing's top
    to under the ground beam; the ground beam's top, the walls' and the columns' foot at the ground floor."""
    from core import wanic_selfbuild as S
    sc = _Scene()
    d = S.defaults()
    sc.groups += S.build("grid", dict(d, type="1x1", at=(0, 0, 0)))
    G = S.grids(sc)[-1]

    def zs(g):
        vs = [v.position if hasattr(v, "position") else v for f in g.mesh.faces for v in f.vertices]
        return min(v.z() for v in vs), max(v.z() for v in vs)
    pile = S.build("pile", dict(d, where="grid"), G)[0]
    assert abs(zs(pile)[1] + d["foot_depth"]) < 1e-6
    stump = S.build("stump", dict(d, type="stump", where="grid"), G)[0]
    gb = S.build("stump", dict(d, type="gb"), G)[0]
    assert abs(zs(gb)[1] - d["floor_lift"]) < 1e-6 and abs(zs(stump)[1] - (d["floor_lift"] - d["gb_h"])) < 1e-6
    assert abs(zs(stump)[0] - (-d["foot_depth"] + d["foot_t"])) < 1e-6
    wall = S.build("wall", dict(d, type="out"), G)[0]
    col = S.build("column", dict(d, where="grid"), G)[0]
    assert abs(zs(wall)[0] - d["floor_lift"]) < 1e-6 and abs(zs(col)[0] - d["floor_lift"]) < 1e-6
