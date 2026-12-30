---
name: skill-venit
description: Everything needed to continue work on WANICNSURVEY (cad/ 3d/ launcher/) and ReadWanicn2027 (readwanicn2027/) for Mr. Venit Thammawong (survey engineer) — the owner's rules and decisions, the repository and module map, how to test/screenshot/build installers without publishing, the full history from the first commit (28 Oct 2026) to now, the engineering conventions (calc book = drawings = BOQ = cutting list, recalculate on every model change, glossary on every sheet), and the open roadmap. Use it at the start of any task in this repository, before changing code, building an installer or answering the owner.
---

# Skill Venit — WANICNSURVEY & ReadWanicn2027

Owner and certifying developer: **นายเวนิช ธัมมะวงษ์ (Venit Thammawong), วิศวกรสำรวจ (survey engineer)**.
Repository `venidnid-creator/wanicn1`, working branch `claude/youthful-pascal-ctgtr0`.
Live Thai log: `docs/WANIC-HANDOFF.md` — read it first, update it after every step.

Reference files (read the one you need):
- `references/history.md` — every version and work group from 28 Oct 2026 to now, installers built.
- `references/modules.md` — repository map and every `wanic_*` module.
- `references/conventions.md` — engineering/drawing conventions and the single-source rules.
- `references/workflows.md` — tests, screenshots, installer build, git, environment gotchas.
- `references/owner-decisions.md` — the owner's decisions (do not ask them again).

---

## 1. The owner's rules (always)

1. **Reply in Thai.** Programs, sheets, reports are Thai; no brand names (Word/Excel) in the UI.
2. **Screenshots before any installer**: build → test → screenshot → `SendUserFile` → wait for «อนุมัติ».
   Commit unapproved work with `[skip ci]`.
3. **Never publish a Release** unless the owner says «อนุมัติเผยแพร่». Installers for testing use `release=false`.
4. **Record everything**: update `docs/WANIC-HANDOFF.md` and this skill; commit and push after each piece.
5. **Ask when unsure** (`AskUserQuestion`, recommended option first); «ตามที่แนะนำ / อนุมัติ» means proceed.
6. **Signature** «นายเวนิช ธัมมะวงษ์ · วิศวกรสำรวจ» on every report, booklet, BOQ and changelog entry.
7. **Copyright**: commercial programs (QuickDesign …) and Thai-Pave/Thai-Slope are studied for the workflow only —
   never copy code, UI, names or files; never upload them to this public repo.
8. **Privacy**: no credentials, licence keys (`READWANICN_LICENSE_KEY`), e-mail or private data in code, commits,
   prompts to outside services or messages. No model names in commits/artifacts.
9. Developer panel on the start screen is mandatory (photo, QR LINE, 093-5838348, Krungsri 666-1-32472-1, free use).
10. Engineering output states it is a tool: a licensed civil engineer must check and sign before construction.

## 2. The single-source rules (owner, 25 Nov — details in `references/conventions.md`)

- **Calc book = drawings (PDF and DXF) = BOQ = cutting list.** Spacings via `wanic_rc.spacing`, beam end stirrups via
  `end_stirrups`, bar counts only via `stirrup_count` / `mesh_count`; beams carry every bar the whole span; footing
  bars as drawn (`nbar` ≥ `need` or fail).
- **A changed model is calculated again, every item** (`B.struct_stamp`, `B.recalc_all`, orange banner, exports
  recalculate first).
- **Every sheet explains its technical terms** (`wanic_glossary`), **no text over text**, permission text on every road
  sheet, characters outside cp874 mapped in `D._DXF_SUB`.

## 3. Where things are (short — full map in `references/modules.md`)

`launcher/` start screen (7 languages, update window, licence) · `cad/` 2D (IngeCAD fork: PDF import, paper blocks,
«เวนิช» font) · `3d/` 3D (IngeTrazo fork): plugins `wanic_building`, `wanic_rc`, `wanic_road`, `wanic_takeoff`,
`wanic_profiles`; engineering in `3d/core/wanic_*.py` · `readwanicn2027/` PDF program · `installer/`,
`.github/workflows/build-windows.yml`. `3d/core/road/*.py` must stay byte-for-byte the CAD's.

## 4. How to start a task

1. Read `docs/WANIC-HANDOFF.md` (end of file = latest) and this skill.
2. Restate the request in Thai; for a big one propose a plan (lettered items) and wait for approval.
3. Find the code (`references/modules.md`), change it, add/extend tests, run them in small sets
   (`references/workflows.md`).
4. Screenshot, send, ask for «อนุมัติ»; commit `[skip ci]`, push; log in the handoff.
5. Installer only when ordered or after approval of a batch — `release=false`, check with `send_later`.

## 5. Current state (26 Dec 2026)

**Latest (30 Dec, last of the day):** CSV import → A3 parcel map (wanic_parcel_map), building turn in lot_from_model — history (119). **Before (30 Dec, late):** survey tab «ทิศ มุม ปรับแก้ รายงาน» (wanic_parcel + PDF), site-plan label placer — history (118). **Before (30 Dec, night):** zoning base data from the notices' maps, site plan from the model's pegs, balanced piles — history (117). **Before (30 Dec, final):** numpy truss solve + one-thread BLAS, dome dialog debounce, arched sets' elevations/roof plan; full run 1,352 passed — history (116). **Before (30 Dec, last):** book written whole (.part → replace), book footing cards as the calc, lateral check before printing, narrow room names along, ปร.4 rounded — history (115). **Before (30 Dec, later):** gable board down to the lower front gables, symmetric column bars in book/sheets, GB least stirrups on widening, footing mesh ≥ 0.10 m, dashed unpriced BOQ cells — history (114). **Before (30 Dec):** boxing camp review — 12 fixes (book province gate + site stamp, camp facts in the book, joints/pedestal calc, 5 new sheets incl. SN and 3-D, BOQ trades and own steel prices, back-up per grid) — history (113). **Before (29 Dec, last):** click a piece → its calc result («🔍 ผลคำนวณชิ้นที่เลือก») + view-grid overlap fix — history (102); installer 2026.12.29.3 built, not published;  zoning for any province on demand (search + PDF import) — history (99);  3-D moment/shear diagrams (wanic_moment3d) + porch-roof lap — history (98);  structure tools — ratio map + summary window (wanic_struct_summary) — history (97); relief fixes — history (96). **Before:** relief-house screenshots — fittings inside walls, front door, barge board instead of the gable edge rafter, pipes round columns/beams with 90° elbows — history (96). **Earlier (29 Dec, later):** the 6 review fixes, roof spacing by strength (AD.roof_spacing), zoning per province (wanic_zoning, Phuket) — history (95). **Earlier (29 Dec):** sports dome (wanic_dome) and boxing camp 3 sizes × portal/arch (wanic_boxing) with calc chapters, BOQ parts, 3-D, sheets; unit-material breakdown in the back-up sheet; split-level roof 10 cm past the fascia — history (94). **Earlier (28 Dec):** review of the 1-bed พังงา house, 15 fixes (whole-building checks on the cover + autofix, wall bands, GB split, studs by wind, price plausibility, DXF R2010) — history (93). **Earlier (27 Dec):** new sets gwood/mwood/swood (1–4 beds) + U pool villas 2–8 beds; roof change on a built house unlocks a set — history (86); sheet «ตารางถอดแบบ» (trade tables, BK.tables) + U villa/roof-half fixes from the earthquake check — history (87); MW arch wall, GW counter, own 1/3/4-bed set plans — history (88); the 16 takeoff items from the owner's workbooks — history (89).

**Earlier (26 Dec):**
- (85, 27 Dec) Every model material is on the bill: BR.check_model_kinds / MODEL_BOQ_WORDS (add a new kind there); soffit fixings, AC plate, sarking, shower screen, wet zone, plant pots added.
- (84, 27 Dec) No column in a stair flight (stair_nodes/banned, fit_stair fewest hits, BIZ-CAFE-4 replanned). «แก้ไขทุกข้อ» 11 review items: covering fails below the maker's least slope (concrete 17°) → auto metal sheet; WSD labels; STAAD 0.525E only; carport ≤ 0.90; main cable by meter; no GT without kitchen; BOQ note points to the missing-price search; 2564 safety rule; label clashes; NOTCH_MAX 2.0. Owner must rebuild the model to see them.
- (82–83, 27 Dec) Shed L notch: the house rafter runs on under the next part's side barge (corner stays open — the owner rejected a full rectangle); its longer cantilever is in the calc and in section choice. Consumer unit only on a real wall (M.panel_x).
- (76, 27 Dec) Shed roofs share one rafter line set over every part; build() saves typed fields first; porch_doors() puts a door behind stepped porches (not DPT/GOV).
- Test installer **2026.12.26.2** (run 51984724348, commit bbb0042, artifact 17929540310) with the (74) fixes — not published.
- (74) Fixed the owner's findings on test build 2026.12.26.1: resources/standards bundled (BOQ/export/rebar crash), formwork lifted to its footings, stale formwork removed on rebuild, saves start in Documents\WANICNSURVEY. Every resource folder the code reads must be listed in 3d/ingetrazo.spec (tests/test_spec_bundles_resources.py).
- Test installer **2026.12.26.1** (run 51953980692, commit c59c95a, 434,824,375 bytes + passgen) — owner «ยังไม่เผยแพร่».
  Published Release is still 2026.12.09.x; publish only on «อนุมัติเผยแพร่ <version>».
- Full workflow list 26 Dec: 112 files, 1,194 passed, 1 failed (fixed: GOV-OFFICE-S toilet door), 7 skipped.
- Back-up sheet for every trade (pile → roof, 20 sections + «21. รายการอื่น»): cards per member type with a picture,
  step-by-step arithmetic, bars per member, check per BOQ line and per bar size, rollup per trade; A4 portrait print
  (see `references/modules.md` → Back-up sheet). DPT-413 pile: 57/57 checks, 29 pages.
- Roof handout (26 Dec, 16 pages) is in `wanic_calc`: eave cantilever on rafters and hips, frame weight, tile 54,
  sarking 6 / roof ceiling 25 (checkboxes), sag rods past 3 m, `covering_rules`, wall plate = wind lift only on ring
  beams (`C.plate_anchor`, J-bolts). The handout's wind formula (Ce·Cq·qs) is an old textbook — the program keeps
  กฎกระทรวง/มยผ. 1311 (newer-document rule).
- Public designs: 109 DPT + GOV layouts all pass `AU.design` (sweep 26 Dec); GOV-PAO-1 has no published drawing (stays
  «ยังไม่ได้ถอด»). Every catalogue house (2,819) and public design (186) has a paint scheme.
- Open list is empty except what waits on the owner; the owner dropped (26 Dec «ตัด 3 ออก») ปร.4-6 PDF, TikTok,
  metal-sheet wall price, publishing 2026.12.25.1, ว809 — do not ask again.

**Earlier state (kept for reference):**

- 22 Dec: structures are designed by WSD (fs) by default; upper columns keep the ground section (bars may be lighter);
  fs SD40 1,700 · SD30 1,500 · RB 1,200 (owner 22 Dec) · steel sections from `wanic_steel_tables` (มอก. tables) · portal-frame tables `wanic_portal_tables`; no lower roof (any type) runs into a taller wall; the soffit has vent grilles. Nothing covers a stair opening (tiles too); upper pipes stand against walls (`wall_spot`); fail-dialog select-all applies roof and car-port column fixes. The owner's 20–21 Dec list is in
  `references/history.md` (22 Dec entries); finish it and run the full suite before asking «อนุมัติ» for the .exe.
  22 Dec (8): waist-slab stairs 12 cm with calc, one way down, low gallery roofs, downpipe hangers, AC outside, real devices, minimal canopy frame, garden tap on the wall.
  22 Dec (10): sets 58–60 (HC.SET_FAMILIES, 165 houses).
  22 Dec (11): item 55 survey menu (core/wanic_survey.py, core/wanic_survey_std.py, plugins/wanic_survey.py, launcher «งานสำรวจ»).
  22 Dec (12): items 56 road standards in the Profile panel (core/wanic_road_profile*.py), 57 front doors D301–D320, 61 build-by-part toolbar (plugins/wanic_build_bar.py), 62 footing rebar tool (core/plugins wanic_rebar_tool.py).
  22 Dec (13): item 64 — pile advice from the boring log, least vertical-curve length, survey points onto รทก.
  22 Dec (14): items 18/19 — BOQ review vs กรมบัญชีกลาง rules and the model (core/wanic_boq_review.py), car-port/pool tie wire, pile price rows.
  25 Dec (55): take-off audit — every model object named with a quantity; the BOQ uses the model's own walls, tiles, pipes, fish plates, doors (check_objects/check_model_items).
  22–23 Dec (16): fc = 0.375fc′ (owner); price search from สนค. (index.tpso.go.th) province → neighbours → region → ส่วนกลาง with sources.
  22 Dec (9): porch↔hall doors, auto doors/windows, picture cache stamp, verge joins, 5D button, upstream IngeTrazo 0.6.6 (next merge base v0.6.6).
- Published: **2026.12.09.2** (latest Release). Owner 15 Dec «เผยแพร่ทุกเวอร์ชั่น ยกเว้นเวอร์ชั่นล่าสุด» → asked, answer:
  publish only **2026.12.09.3** (run 48354645087, commit 7e195d2); the 8 older test builds 12.02.1–12.09.1 stay
  unpublished. Pushing the tag from the session was refused (the git proxy only takes the working branch) — the
  owner creates the Release on GitHub (tag v2026.12.09.3, target 7e195d2); the tag run then builds and attaches.
- Test installer **2026.12.15.1** built (run 49469291317, artifact 16847682811, 410 MB) — the owner is trying it;
  publish only on «อนุมัติเผยแพร่ 2026.12.15.1».
- Licence (24 Dec, owner): NO password — `wanic_license.PASSWORD = False`, `TRIAL_MONTHS = 12`: opens for one year from the first start, then stops (notice). The 17 Dec rule (1 month, then password n=1 opens a year) sits behind PASSWORD True.
- Paint schemes `core/wanic_paint.py` (model = picture via `HR.face_color`); roof-space walls only at real steps (`_level_edge_along`).
- Test installer **2026.12.17.1** built 17 Dec (run 50020058875, commit 36fcd42, artifact 17101694599, 413 MB):
  cantilever slab, door canopy, ramp, torsion, NO_RAMP, book-fit fix. Not published — only on «อนุมัติเผยแพร่ 2026.12.17.1».
- **Standards conformance (15 Dec)**: `3d/tests/test_wanic_standards.py` pins every clause value — กฎกระทรวง 2566
  ข้อ 6/7/8/11/13/14/16, ประกาศ มท. 2567 WSD, ACI/วสท. limits, มยผ. 1101-64 ตาราง 13 covers, มยผ. 1311-50 wind,
  มยผ. 1301/1302-61 seismic. A change that breaks one of these breaks conformance — fix the code, not the test.
  Not yet verified against the original text (owner to send the PDFs): วสท. 011008/1007, มยผ. 1311-50,
  มยผ. 1301/1302-61 (ACI 318 / ASCE 7 values used, safe side).
- Covers (มยผ. 1101-64 ตาราง 13): indoor slab 2 · beam 3 · column 3.5 · footing 7.5 · stump 4/5 · exterior and
  on-ground slab 4 · ground beam (`ground`) and exterior beam (`exterior`, from `B.outer_beam_marks`) 4, 5 for bars
  > 16 mm — all through `R.cover_of(spec, kind)`; `R.beam_depth` uses it.
- Impact loads ข้อ 16: `B.IMPACT` / `B.impact_factor` on extra beam loads (lift +100, motor +20, recip +50, hung +33).
- Plane frame per grid line (`core/wanic_frame_line.py`) in the calc book — layout approved by the owner.
- Sample houses (15 Dec): catalogue of 1,600 in `core/wanic_house_catalog.py` (8 roof families × 100 one- and 100 two-storey, not controlled work), renders in `core/wanic_house_render.py` (4 sides, cache in ~/.wanicnsurvey/house_renders, sheet); `core/wanic_house_gallery.py` — roof · style · sample (≤ 2 storeys) → a complete house (rooms, doors, windows, stair, furniture) built at once from the panel group «🏡 สร้างบ้านจากแบบตัวอย่าง»; tests `3d/tests/test_wanic_house_gallery.py`. Every generated room meets the law minimums (HC.ROOM_LAW, G.room_law — กฎกระทรวง 55 ข้อ 3, 4, 20–23; owner 16 Dec «ทุกห้อง… เป็นไปตาม พรบ.ควบคุมอาคาร และกฎกระทรวง»); keep it so when changing plans. 16 Dec: + บ้านแถว 2/3/4 คูหา × 100 and พูลวิลล่า 2–6 ห้องนอน × 100 (HC.POOL_FAMILIES, pool in `core/wanic_pool.py`: 3-D kinds pool/pool_equip, BOQ, plan, budget) — catalogue 2,400 codes. Finishes (16 Dec): `core/wanic_tiling.py` (screed + floor/wall tiles per room by use, colours CAT.FLOOR_COLORS — not TILE_COLORS, that is roofs) and `core/wanic_arris.py` (structure plaster + จับเซี้ยม 3 cm, no brand names). Footings (16 Dec): combined footings are sized for the gross bearing (back-fill included, `CF.design(depth=)`), the car port footing auto-grows (`AU.design_carport_footing`, `settings["carport_foot"]`), every footing on soil needs d ≥ 0.15 m over its bars (`C.D_MIN_SOIL`); tests `3d/tests/test_wanic_cf_autofix.py`. The model of a sample house is painted in its render palette (`HG.paint_model`, called from `B.build`) — keep the model and `wanic_house_render` in step.
- Lateral (16 Dec, DPT-413 comparison): `wanic_frame.frames` models the stumps (pinned on spread footings, fixed on pile caps) and the ground beams (`base`, `gb`); `LT.ground_beam_checks`, `AU.ground_beam_fix`; `AU.lateral_fix` adds bars before a bigger section (`data['_lat_as']`, `data['_lat_foot']` kept through the gravity re-run, popped at the end of `AU.design`); `R.COL_END_S` 0.075.
- Seismic site values (26 Dec): Ss/S1 come from `core/wanic_seismic_map.py` (data `3d/resources/standards/mpy1301_ss_s1.json`, มยผ. 1301/1302-61 rev.1 table 1.4-1 + Bangkok basin 1.4.5.2) — district, else the province max; in the basin `L.design_sds_sd1` uses the zone's SDS/SD1/Sa straight. Never type Ss/S1 by guess. Wall plate on ring beams: `C.plate_anchor` (wind lift between J-bolts, `B.plate_bolts` in 3-D/BOQ).
- Cut-away pictures (16 Dec): `core/wanic_house_render.py` `render(cut=)`, `section_cuts`, `section_views`, `cached_sections` (bump `CUT_V` when the cuts change); panel buttons `hg_cut_bs` in `plugins/wanic_building.py`. Footing clash → piles: `AU.footing_clashes` in `core/wanic_autodesign.py`.
- Calc book order (16 Dec): `BK.chapters(n)` — plans, trace, roof, lv{n} (roof beams → top columns) … lv0 (ground slab, GB, stumps), footing, pile, lateral, carport, summary; `beam_pages(levels=)`, `column_pages(floors=)`, `CC.slab_pages(floors=)`. Load trace `core/wanic_calc_trace.py` (chains/pages) from `res_all["col_src"]` built in `C.analyse`. `Book.sign_box()`/`wrap()`; `text()` and `plain()` never run into the signature. Overlap check script idea: monkeypatch Book.page/text like tests/test_wanic_calc.py::test_no_text_over_another_in_the_book and run on POOL2-2-001, GABLE-2-086, HIP-1-001. Septic tank / grease trap ≥ 3 m from a pool: `MEP.pool_keepout`, `clear_of_pool`, `tank_spot`.
- 1.3 อาคารพาณิชย์ โรงงาน (25 Dec): `core/wanic_biz_plans.py` — the program's own 21 designs (BIZ-GAR/SCR/WH/CAFE/MART, groups biz_*), merged into wanic_public_plans; open bays = grid pieces of one name (bay words in `B.SPLIT_WORDS`), `HG.BIZ_BAYS` are door hubs with their own front door; `use` per layout (warehouse 500 / retail 400). Panel row `hg_pub['biz']`.
- Public designs (16 Dec): 1.1 DPT (103, `core/wanic_public_plans_data.py`) and 1.2 government (`GOV`) in `core/wanic_public_plans.py`; a design builds only once its plan is read into `LAYOUTS` (front = y 0, rooms as HG samples, `lift`, `settings`, `law`/`check` counts); panel rows `hg_pub`. Groups dpt_house/dpt_quake/dpt_row/dpt_temple; open spaces (`HG.OPEN_SPACES`) need no door and count as outside for windows. `settings.building_kind = "public"` (no bedroom/bath asked, ground HALL gets windows); a big room is read as grid pieces of one name (`B.split_room`/`SPLIT_WORDS`: no wall between, one door, vent summed); `SAME_PLAN` copies a layout; rows use `units` + `unit_of`. Status 17 Dec: 103/103 DPT + GOV-RES-3 (owner's set A01, group gov_housing) + GOV-LAND-M/L/X, GOV-SAO-1. Loads by use: `PP.use_of` → `calc.use` (กฎกระทรวง 2566 ข้อ 11); barrier-free advice `HG.access_lines` (`HG.ACCESS`, from DPT-426) and the modelled ramp `core/wanic_access.py` (3-D kind «access» + BOQ). No brand names in what the program writes (owner: «ไม่ต้องโฆษณาปูน», «ลบชื่อยี่ห้อ ซีแพคโมเนีย»). RC roof slab (17 Dec): `settings.roof_slab` / `roof="flat"` (`B.FLAT_ROOF`) / `roof_raise` (posts `L["deck_post"]`); roof-slab entries sit in `E["slabs"]` at floor n with `roof_slab: True` — use `B.room_slabs(E)` wherever a slab stands for a room. Column grid (17 Dec): `settings.column_grid` → columns only on grid intersections, `E["carry"]` names the beam line carrying each column-free node; calc solves secondary beams first (`_order_carried`, `_merge_free_joints`). Grid lines across rooms get beams (`B.grid_beam_segments`, `grid_beam: True`; calc splits the panels); roof-slab panels load the level-n beams (`rooms_by_level[n]`). Beam detail sheets merge spans across carried joints and draw «วางบนคาน» (`beam_lines(...)["supports"]`); frame lines hold carried joints on `rollers`. Hanging balconies `E["hang"]` (cantilever beams, posts on the tips, roof-down run order); every `Member` has `dl`/`ll` text — a new member must set them (test checks all).
- Cantilevers and small pieces (17 Dec): hanging balconies `B.cant_rooms`/`hang_nodes` (`E["hang"]`, cantilever beams, tip point loads); RC cantilever slabs `data["cant_slabs"]` → `E["slabs"]` `cant_slab` (`C.cant_slab_check`, `C.beam_torsion`, `AD.torsion_fix`); door canopy `B.canopy_spots` → `C.canopy_checks` (tube `CANOPY_TUBE`, arms `CANOPY_ARM`, point loads on the ground beam); ramp `AC.checks` (none on `PP.NO_RAMP`: crematoria, bell towers — `settings.ramp = False`). Every `Member` carries `dl`/`ll` text (unfactored, with the clause).
- Pile caps: `B.PILE_CAP_D_MIN` 0.30 m over the bars (ACI 13.4.2.1); `footing_struct` returns `gov`. House sheet: `HR.sheet(k=2)`, renders at `HR.SHEET_VIEW` — never blow up a small picture.

### Before an installer build (lesson of 15 Dec)
- **Owner rule 24 Dec «ทุกครั้งที่มีการแก้ไขข้อมูลให้นำสิ่งที่แก้ไขเข้ามาปรับปรุงในโปรแกรมก่อนทำ exe ทุกครั้ง»:** before every .exe, every change of data the owner made or approved (decisions, values, files, corrections) must already be in the program and committed; list them in the report before dispatching the build.

1. Run **the workflow's own list** locally — `tools/run_tests_apart.py -j 3` with the files of the workflow's
   `run_tests_apart.py` line (112 files, ~75 min; exact commands in `references/workflows.md`). Not a hand-picked
   subset. Add every new test file to that line.
2. Long text in book tables or sheet tables must fit with the **Windows** font (wider than the container's):
   `Book.table` wraps a cell at « · » (`_split2`); sheet tables: one item per row.
   `Book.fit` re-measures at the drawn size (17 Dec: proportional shrinking overflowed on Windows).
3. Only on the owner's order («สร้างตัวติดตั้งทดสอบ» / «อนุมัติ»): dispatch `release=false` with `YYYY.MM.DD.N` via
   `gh api` REST; wait with a background until-loop; record run, commit and artifact size in history + handoff.
4. Changes go into the program and are committed before the .exe (owner 24 Dec); list them in the report.

### Publishing a version (only on «อนุมัติเผยแพร่ …»)

- The current branch's code: dispatch `build-windows.yml` with `release=true`.
- An **older tested build**: a tag `vX.Y.Z.N` at that run's `head_sha` — the tag run rebuilds that code and
  publishes with that commit's `installer/release-notes.md`. The session cannot create it (tag pushes and
  `gh api git/refs` are refused): the owner makes it on GitHub — Releases → Draft a new release → tag
  `vX.Y.Z.N`, Target = the commit → Publish.

## 6. Roadmap (confirm with the owner before starting)

0. (26 Dec) Owner is testing 2026.12.26.1; next work comes from his review. Items 2–4 below are older notes.
1. Publish on order (`release=true`) the version he names.
2. (Checked 15 Dec) the 30 Nov list is done: bathing room, owner figure, road AI 1970/ทช., LandsMaps, 7 languages,
   item 28 outside drain. Fire law now per กฎกระทรวง 2563 (47 repealed); PCA 1984 cancelled; title block designed by us
   (owner 15 Dec). Exports: warn only, decided 15 Dec.
3. No open questions (15 Dec): Rb = fy RB in the design-values dialog; «ค่าเริ่มต้น…ออโต้» done as (ก)(ข)(ค).
   Waiting on the owner: test of 2026.12.15.1; PDFs of วสท. 011008/1007, มยผ. 1311-50, มยผ. 1301/1302-61.
4. Thai-Slope if ordered; PDF fills as hatches; 2D catalogs for the new languages; ReadWanicn2027 in step.

When the owner gives a new request: restate it in Thai, plan if large, build → test → screenshot → approval →
installer (not published) → publish on order, recording each step in `docs/WANIC-HANDOFF.md` and this skill.
- Standards and price lists: the newest set wins; an old set not cancelled is used as amended by the new one, a cancelled one is dropped (owner 26 Dec, owner-decisions.md).
