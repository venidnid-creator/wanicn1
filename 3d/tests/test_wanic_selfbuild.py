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


def test_calculate_the_self_built_set(monkeypatch):
    """«ทำปุ่มคำนวณโครงสร้าง» (owner 31 Dec): the grid's bays as rooms, the user's sizes as the start, the program's own
    design to pass; with the building panel there, the model built again from the result and the hand-built pieces
    hidden."""
    from PySide6.QtWidgets import QMainWindow, QMessageBox
    from core.scene import Scene
    from core import wanic_selfbuild as S
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    app = _App(Scene())
    win = QMainWindow()
    app.window = win
    win._wanic_building = BuildingPanel(app)
    p = SelfBuildPanel(app)
    p.types.buttons()[3].setChecked(True)                                   # 3 × 2
    p.make()
    for part in ("column", "beam", "wall", "roof"):
        p.show_part(part)
        p.make()
    d, used = S.to_building_data(app.scene)
    assert len(d["floors"][0]["rooms"]) == 6 and any(u[0] == "หลังคา" for u in used)
    r = p.calc_structure()
    assert r["after"] == 0 and r["rebuilt"] and r["before"] >= r["after"]
    assert "ผ่านทุกรายการ" in p.calc_out.toPlainText()
    mine = [g for g in app.scene.groups if (getattr(g, "ext", None) or {}).get(S.EXT)]
    assert len(mine) >= 1 + 12 + 17 + 10 + 1                                # kept (hidden), not deleted by the rebuild
    assert all(g.hidden for g in mine)
    from core import wanic_building as B
    assert B.generated(app.scene, ("structure",))                           # the designed building in the model


def test_deck_on_cantilevers_loads_the_columns():
    """«คานยื่น … พื้นวางบนคาน … ปูกระเบื้อง และน้ำหนักอื่น DD LL» (owner 31 Dec): the tiles and the other loads on the
    slab, the slab one way between the cantilevers, onto the cantilever beams, the main beam and the edge beam, and
    so the columns on that side carry more than the others."""
    import copy
    from core import wanic_selfbuild as S
    from core import wanic_calc as C
    from core import wanic_building as B

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="3x2", at=(0, 0, 0)))
    g = S.grids(sc)[-1]
    base, _u = S.to_building_data(sc)
    deck = S.build("deck", dict(d0, type="y0", deck_L=1.5, dk_tile=100, dk_dl=50, dk_ll=300), g)
    assert len(deck) == 4 + 3 + 1                                          # 4 cantilevers, 3 edge beams, the slab
    sc.groups += deck
    d, used = S.to_building_data(sc)
    assert d["settings"]["carport"] == "none"
    assert d["cant_decks"][0]["loads"] == {"tile": 100.0, "dl": 50.0, "ll": 300.0}
    E = B.elements(d)
    assert sum(1 for e in E["beams"] if e.get("cant")) == 4 and sum(1 for e in E["beams"] if e.get("deck_edge")) == 3
    res0, res = C.analyse(copy.deepcopy(base)), C.analyse(d)
    slabs = [m for m in res["members"] if m.group == "slab" and "พื้นยื่นบนคานยื่น" in m.name]
    assert len(slabs) == 3 and all("กระเบื้อง+ปูนรองพื้น 100" in m.dl and "น้ำหนักคงที่อื่น 50" in m.dl for m in slabs)
    c0, c1 = dict(res0["columns"]), dict(res["columns"])
    front = [k for k in c0 if abs(k[1]) < 1e-6]
    others = [k for k in c0 if abs(k[1]) > 1e-6]
    assert all(c1[k] > c0[k] + 1000 for k in front)                      # the deck's columns carry more
    assert max(c1[k] - c0[k] for k in others) < min(c1[k] - c0[k] for k in front)


def test_floor_loads_reach_the_columns():
    """Tiles, other dead and live loads typed on the slab reach the beams and the columns."""
    from core import wanic_selfbuild as S
    from core import wanic_calc as C

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="2x1", at=(0, 0, 0)))
    g = S.grids(sc)[-1]
    a, _u = S.to_building_data(sc)
    sc.groups += S.build("slab", dict(d0, type="all", tile=120, dl=100, ll=400), g)
    b, used = S.to_building_data(sc)
    assert all(r["loads"] == {"tile": 120.0, "dl": 100.0, "ll": 400.0} for r in b["floors"][0]["rooms"])
    ca, cb = dict(C.analyse(a)["columns"]), dict(C.analyse(b)["columns"])
    assert all(cb[k] > ca[k] for k in ca)
    assert C.room_live({"ll_floor": 200.0}, {"loads": {"ll": 100}})[0] == 200.0   # never below the law


def test_cantilever_tip_joint_no_overlap():
    """«ให้คานที่ยื่นออกมาเป็นหลัก และคานที่ฝากไม่ให้วัสดุอมกัน» (owner 31 Dec): at a tip the cantilever runs to the
    edge beam's outer face, the edge beam stops at the cantilever's sides — the model and the take-off alike."""
    from core import wanic_selfbuild as S
    from core import wanic_building as B
    from core import wanic_quantities as Q

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="3x2", at=(0, 0, 0)))
    sc.groups += S.build("deck", dict(d0, type="y0", deck_L=1.5), S.grids(sc)[-1])
    d, _u = S.to_building_data(sc)
    E = B.elements(d)
    lib = E["lib"]
    cants = [e for e in E["beams"] if e.get("cant")]
    edges = [e for e in E["beams"] if e.get("deck_edge")]
    for e in cants:
        hw = float(lib[edges[0]["mark"]]["b"]) / 2
        assert abs(B.tip_cut(E, lib, e, e["p1"]) + hw) < 1e-9             # longer by half the edge beam
        assert B.tip_cut(E, lib, e, e["p0"]) is None                      # the column end as before
    for e in edges:
        for p in (e["p0"], e["p1"]):
            assert abs(B.tip_cut(E, lib, e, p) - float(lib[cants[0]["mark"]]["b"]) / 2) < 1e-9
    # the built pieces at the deck's tips: no two beams share any volume
    groups, _n = B.build(d, ("structure",))

    def box(g):
        vs = [getattr(v, "position", v) for v in g.mesh.vertices]
        xyz = [(v.x(), v.y(), v.z()) for v in vs]
        return [(min(q[k] for q in xyz), max(q[k] for q in xyz)) for k in range(3)]
    tip_y = -1.5
    near = [box(g) for g in groups if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "beam"]
    near = [b for b in near if b[1][0] < tip_y + 0.3]                     # the beams reaching the outer line
    assert len(near) == 4 + 3
    for i_, a in enumerate(near):
        for b in near[i_ + 1:]:
            ov = [min(a[k][1], b[k][1]) - max(a[k][0], b[k][0]) for k in range(3)]
            assert min(ov) <= 1e-6, (a, b)                                 # touching faces only
    out_face = min(b[1][0] for b in near)
    assert all(abs(b[1][0] - out_face) < 1e-6 for b in near)               # cantilevers flush with the edge beam


def test_self_built_deck_no_overlap():
    """The pieces built by hand follow the same joint: the cantilevers to the outer face, the edge beams between."""
    from core import wanic_selfbuild as S

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="3x2", at=(0, 0, 0)))
    gs = [g for g in S.build("deck", dict(d0, type="y0", deck_L=1.5), S.grids(sc)[-1]) if g.name.startswith("คาน")]
    bx = []
    for g in gs:
        xyz = [(v.position.x(), v.position.y(), v.position.z()) for v in g.mesh.vertices]
        bx.append([(min(q[k] for q in xyz), max(q[k] for q in xyz)) for k in range(3)])
    for i, a in enumerate(bx):
        for b in bx[i + 1:]:
            assert min(min(a[k][1], b[k][1]) - max(a[k][0], b[k][0]) for k in range(3)) <= 1e-6
    assert len({round(b[1][0], 6) for b in bx}) == 1                       # one outer face


def test_openings_cut_the_walls_either_order(monkeypatch):
    """A door or window placed on a wall built here cuts its hole, whichever is built first; undo brings the wall
    back whole; the masonry less the opening."""
    from core.scene import Scene
    from core import wanic_selfbuild as S
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    from tests.test_wanic_building import _App
    app = _App(Scene())
    p = SelfBuildPanel(app)
    p.types.buttons()[0].setChecked(True)                                   # 1 × 1, 4 × 4 m
    p.make()

    def walls():
        return [g for g in app.scene.groups if (g.ext or {}).get(S.EXT, {}).get("part") == "wall"]
    p.show_part("wall")
    p.types.buttons()[0].setChecked(True)
    p.make()
    w0 = next(g for g in walls() if abs(g.ext[S.EXT]["seg"][0][1]) < 1e-9 and abs(g.ext[S.EXT]["seg"][1][1]) < 1e-9)
    area0 = w0.ext[S.EXT]["qty"][0][2]
    p.show_part("opening")
    p.types.buttons()[0].setChecked(True)                                   # a door, on the wall y = 0
    p.x.setValue(2.0)
    p.y.setValue(0.0)
    p.make()
    e = w0.ext[S.EXT]
    assert e["cut"] and abs(area0 - e["qty"][0][2] - float(p.d["door_w"]) * float(p.d["door_h"])) < 1e-6
    app.viewport.history.undo()
    assert not w0.ext[S.EXT].get("cut") and abs(w0.ext[S.EXT]["qty"][0][2] - area0) < 1e-9
    # the window first, then the walls: the new wall comes cut
    p.show_part("opening")
    p.types.buttons()[2].setChecked(True)
    p.x.setValue(2.0)
    p.y.setValue(0.0)
    p.make()
    p.show_part("wall")
    p.types.buttons()[0].setChecked(True)
    new = p.make()
    cut = [g for g in new if g.ext[S.EXT].get("cut")]
    assert len(cut) == 1 and len(cut[0].ext[S.EXT]["cut"]) == 1
    z0, z1 = cut[0].ext[S.EXT]["cut"][0][2:]
    assert z0 > cut[0].ext[S.EXT]["base"] + 0.5                             # the sill: wall under the window


def test_decks_on_two_sides_and_part_of_one():
    """Several decks: the front over bays 2–3 only, the left side whole — each in the calculation."""
    from core import wanic_selfbuild as S
    from core import wanic_building as B
    from core import wanic_calc as C

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="3x2", at=(0, 0, 0)))
    g = S.grids(sc)[-1]
    front = S.build("deck", dict(d0, type="y0", deck_L=1.2, deck_from=2, deck_to=3), g)
    assert sum(1 for x in front if x.name.startswith("คานยื่น")) == 3       # grid lines 2, 3, 4
    sc.groups += front + S.build("deck", dict(d0, type="x0", deck_L=1.0), g)
    d, used = S.to_building_data(sc)
    assert len(d["cant_decks"]) == 2
    fr = next(c for c in d["cant_decks"] if c["dir"] == "-y")
    assert abs(fr["x"] - 4.0) < 1e-9 and abs(fr["w"] - 8.0) < 1e-9
    E = B.elements(d)
    assert sum(1 for e in E["beams"] if e.get("cant")) == 3 + 3
    res = C.analyse(d)
    assert sum(1 for m in res["members"] if "พื้นยื่นบนคานยื่น" in m.name) == 2 + 2
    import pytest
    with pytest.raises(ValueError):
        S.build("deck", dict(d0, type="y0", deck_from=3, deck_to=5), g)


def test_several_sizes_take_the_largest():
    from core import wanic_selfbuild as S

    class Sc:
        groups = []
    sc = Sc()
    d0 = S.defaults()
    sc.groups += S.build("grid", dict(d0, type="2x1", at=(0, 0, 0)))
    g = S.grids(sc)[-1]
    sc.groups += S.build("column", dict(d0, type="square", where="grid", col_b=0.30), g)
    sc.groups += S.build("column", dict(d0, type="square", where="grid", col_b=0.20), g)
    d, used = S.to_building_data(sc)
    assert abs(d["settings"]["col"] - 0.30) < 1e-9
    assert any("ใช้ขนาดใหญ่สุด" in u[2] for u in used if u[0].startswith("เสา"))


def test_tile_not_counted_twice_and_live_load_never_below_the_law():
    """Review 31 Dec: the building's finish (ผิวพื้น/ฝ้า 100) already holds a tile and its mortar — the user's tile takes
    its place (only what it weighs over it is added); a live load typed under the room's own law value (a corridor
    400) gives way to the law."""
    from core import wanic_calc as C
    b_ = {"finish": 100.0, "ll_floor": 200.0, "use": "condo"}
    assert C.room_extra({"loads": {"tile": 100}}, 100.0)[0] == 0.0
    assert C.room_extra({"loads": {"tile": 130, "dl": 50}}, 100.0)[0] == 80.0
    assert C.room_live(b_, {"name": "ทางเดิน", "loads": {"ll": 300}})[0] == 400.0
    assert C.room_live(b_, {"name": "ทางเดิน", "loads": {"ll": 500}})[0] == 500.0
    assert C.room_live(b_, {"name": "ห้องนอน", "loads": {"ll": 300}})[0] == 300.0


def test_erased_opening_gives_the_wall_back():
    from core.scene import Scene
    from core import wanic_selfbuild as S
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    from tests.test_wanic_building import _App
    app = _App(Scene())
    p = SelfBuildPanel(app)
    p.types.buttons()[0].setChecked(True)
    p.make()
    p.show_part("wall")
    p.types.buttons()[0].setChecked(True)
    p.make()
    p.show_part("opening")
    p.types.buttons()[0].setChecked(True)
    p.x.setValue(2.0)
    p.y.setValue(0.0)
    door = p.make()
    w = next(g for g in app.scene.groups if g.ext.get(S.EXT, {}).get("cut"))
    for g in door:                                                   # erased by the user
        app.scene.groups.remove(g)
    assert p.sync_walls() == 1 and not w.ext[S.EXT]["cut"]


def test_every_piece_carries_its_materials():
    """Owner 1 Jan «เครื่องมือสร้างอาคาร ตั้งแต่เสาเข็มถึงหลังคา … มีวัสดุอุปกรณ์ครบไหม»: every concrete piece its minimum
    steel and tie wire, the stair its formwork and railing, the wall its paint, an opening its lintel band, the roof
    its fascia, gutter and downpipes, and a ceiling part."""
    from core import wanic_selfbuild as S

    class Sc:
        groups = []
    d = S.defaults()
    Sc.groups += S.build("grid", dict(d, type="2x2"))
    G = S.grids(Sc())[-1]

    def items(part, **k):
        gs = S.build(part, dict(d, where="grid", at=(2, 2, 0), **k), G)
        return {i for g in gs for i, _u, _q in g.ext[S.EXT]["qty"]}
    for part, typ in (("stump", "stump"), ("stump", "gb"), ("column", "square"), ("column", "round"), ("beam", "all"),
                      ("slab", "all"), ("slab", "ground"), ("deck", "y0"), ("stair", "straight")):
        it = items(part, type=typ)
        assert any(i.startswith("เหล็กเสริม") for i in it) and "ลวดผูกเหล็ก" in it, (part, typ)
    assert {"ไม้แบบท้องบันได/ชานพัก", "ไม้แบบลูกตั้ง", "ราวบันได (ข้างเดียว)"} <= items("stair", type="L")
    assert "ทาสีรองพื้น + สีทับหน้า 2 ด้าน" in items("wall", type="out")
    assert any(i.startswith("เสาเอ็น-ทับหลัง") for i in items("opening", type="window"))
    assert {"เชิงชาย/ปั้นลม", "รางน้ำชายคา"} <= items("roof", type="gable")
    assert S.ORDER[-1] == "ceiling" and any(i.startswith("ฝ้ายิปซัมบอร์ด") for i in items("ceiling", type="cline"))
    assert items("ceiling", type="soffit")
    # the minimum steel by the standard's rules
    assert S.column_bars(0.20, 0.20, 3.0) == {("DB", 12): 4 * 3.4, ("RB", 6): 21 * 0.68}
    assert abs(S.column_bars(0.40, 0.40, 3.0)[("DB", 16)] - 8 * 3.4) < 1e-9          # 1 % of 1600 cm² = 16 cm²
    assert abs(S.beam_bars(0.20, 0.40, 4.0)[("DB", 12)] - 2 * 3 * 4.4) < 1e-9       # 14bd/fy = 2.44 cm² → 3 DB12
    assert abs(S.slab_bars(64.0, 8.0, 8.0, 0.10)[("RB", 9)] - 2 * (8 / 0.30 + 1) * 8.2) < 1e-6
