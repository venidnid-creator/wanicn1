# History — from the first commit to now

Owner: นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ). Repository `venidnid-creator/wanicn1`, branch `claude/youthful-pascal-ctgtr0`.
Every version below was built as a Windows installer by `.github/workflows/build-windows.yml`. Versions up to
2026.11.07.5 were released; from 2026.11.11.1 on they were built for the owner to test (`release=false`) and are
**not published** unless the owner orders it. Details per version: `WANIC-CHANGELOG.md`, `installer/release-notes.md`;
the step-by-step log: `docs/WANIC-HANDOFF.md`.

## 1. October 2026 — the suite is born

| Version | What |
|---|---|
| 2026.10.28 – .28.5 | WANICNSURVEY = IngeCAD 0.6.7 (2D, `cad/`) + IngeTrazo 0.5.8 (3D, `3d/`) in Thai, one Inno Setup installer, CI. .2 ถอดปริมาณ · .3 โปรไฟล์ · .4 ออกแบบอาคาร · .5 roof follows the plan, doors/windows/stairs, ปร.1–ปร.4 (หลักเกณฑ์ 2569). |
| 2026.10.29 – .29.5 | Part library, BOQ 2569, new plan page; copyright in the owner's name; eaves, barge boards, real doors/windows, sanitary ware, room finishes; Monier tiles and caps; roof frame on beams. |
| 2026.10.30 – .30.7 | Province selection; Ministry of Commerce (สนค.) prices by province and month, market fallback; full 2D set export (A · S · SN · EE · M); ปร.4 appended to the drawing set. |
| 2026.10.31 – .31.9 | WANIC ออกแบบถนน: survey import (CL codes, N/E swap of GNSS files), alignment through field PI stakes, vertical curves, cross sections, earthworks, Google Earth, province/district, pavement layers ทช./ทล., A3 road sheets, site map, Thai DXF text, signature boxes. |

## 2. Early November — building, MEP, roads

| Version | What |
|---|---|
| 2026.11.03 – .03.3 | Factor F (ว481), parts cut cleanly, valleys, caps, soffits, structure view, new start screen, full ว480 labour list, layers, standard walls/roof frames, 15 BOQ categories, door/window positions, MEP (categories 11–15), sections, cover/contents. |
| 2026.11.04 – .04.6 | Rebar details, transparency, download counters, version warning, bathrooms with standard plumbing, septic tank, 3D section views, standard trusses, manila/lean-to roofs. |
| 2026.11.06.1 – .06.3 | Raised floor for pipes, pipe fittings, round septic tank, gutters/downpipes, automatic bathroom layout; pavement thickness AI 1970 (asphalt) and Road Note 29 (concrete) vs ทช. standards. |
| 2026.11.07.1 – .07.5 | SD standard pavement sheets (ทถ-2-201/202/302/303); RN29 charts; sign-in before use; drainage DR (ทถ-5), signs TS (ทถ-3); cut/fill sections; road BOQ; superelevation/widening (ทถ-2-104); N E Z and satellite image in the model; Arabic digits everywhere. |
| ReadWanicn2027 **2027.3.0** (released, `readwanicn-v2027.3.0`) | Thai PDF program: sign-in, statistics, saraban documents, spreadsheet, PDF editing, snap, CAD import, printing. Later 2027.4.x on branch `claude/zen-feynman-ptcfng` (update window with download — the model for WANICNSURVEY's). |

## 3. Structural design (11–16 November)

| Version | What |
|---|---|
| **2026.11.11.1** | Start screen 2027 (5 themes, ไทย/EN, 4 cards, developer panel); RC structure design (8 steps grid → rebar/BOQ); structural calculation step 9 (loads roof → piles, continuous beams, SFD/BMD, slab coefficients, P-M, wind); symmetric gables, Thai roof, double gable, timber frame; fast selection; live part data. |
| **2026.11.12.1** | A4 calculation booklet; Truss (matrix, 7 forms + custom, ASD, base plate, welds); steel H/WF; grid mode; purlins/sag rods/tie rods/sheet walls; flat slab + drop (DDM); lateral loads (current + old standards); private estimate 8 categories; SDM/WSD presets. |
| QD study plan 1–8 (approved 12 Nov) | Learned the workflow of a commercial program (QuickDesign) the owner showed — never its code. 1 S sheets from the calculation · 2 steel sheets · 3 booklet cards, advice, per-member fix, symmetric edits, SFD/BMD with capacity lines, «รับเพิ่มได้อีก» · 4 beam point/partial loads, cantilevers, Checkload · 5 RC stairs straight/L/U · 6 A/SN/EE sheets, septic/grease trap by users · 7 two pile sizes, capacity from tests · 8 free drafting (lines → beams/columns/walls, curved/inclined). |
| **2026.11.13.1 / .13.2** | Everything of the QD plan; code checks (exterior −wL²/16, ACI 9.5 min depth + deflection, slender columns, stumps P-M, service load ÷1.4); every panel fits the screen (`ui_fit`). `tools/verify_hand_calc.py` compares the program with 27 hand values. |
| **2026.11.15.1** | Synced with upstream IngeTrazo 0.6.2.1 / IngeCAD 0.8.0 (3-way merge); 5× faster rebuild (hidden tabs don't recount); fewer buttons (menus). |
| **2026.11.16.1** | P1 calc book in plain words («กระทำ / รับได้ / ใช้ไป %»), fail dialog that offers fixes · P2 door/window swing symbols · P3 automatic stairs (6 positions) + railings + stair openings · P4 permit drawing set by storey count · P5 BOQ price gate (0 until a province, orange rows, no export until priced) · P6 per-room MEP. Teaching clip 4:15 min sent 17 Nov. |

## 4. Drawings like the government standard sets (17–23 November)

The owner sent 5 standard house sets of กรมโยธาธิการและผังเมือง and asked for drawings «เหมือน 100 % ทุกแผ่น ยกเว้นกรอบเซ็นชื่อ».
Done sheet by sheet with screenshots and approval: A (index, specification, plans with tags/levels/markers, elevations,
sections, details) → S (S-07/S-09 three rounds: stirrup hooks, footings + ring bar, piles; stairs and slabs) → SN (SN-01..SN-10:
plans, pipe isometrics, septic/grease trap, standard bathroom details, hanger table) → EE (EE-01..EE-06: index/specs, main
panel single line, lighting and socket plans with circuits) → M (M-01, M-02: A/C and ventilation). Modules `wanic_std_sheets`,
`wanic_std_ee`, `wanic_std_m`, `wanic_struct_sheets`, `wanic_stair_sheets`.

## 5. Plan groups ข → ค → ง → จ → ฉ (24–25 November)

- **ข structure/calculation**: ข1 auto-design until really passing (`wanic_autodesign`) · ข2 pass/fail on every RC menu ·
  ข3 DL/LL separate load cases, reactions, SFD/BMD graphs, load-behaviour picture · ข4 new booklet cover/layout ·
  ข5 standards from the owner's PDFs (กฎกระทรวงการออกแบบโครงสร้างอาคาร 2566 + ประกาศ มท. 2567, seismic by province) ·
  ข6 no material list until designed · ข12 from the owner's own WanicnDesign program (written ourselves): plane frames +
  storey drift (`wanic_frame`), combined footings (`wanic_combined`), live-load reduction (never for ข้อ 14 uses),
  precast slabs, fire rating + column cover set automatically (`wanic_fire`), 10 m bar cutting list (`wanic_cutting`),
  CPM schedule + S-curve + installments (`wanic_schedule`).
- **ค model/menus**: stairs (head/tail swap, drag in preview, SB1/SB2 beams, landing at the column line, railings + newels),
  ceilings only on the top floor (bathrooms below), no wall across open corridors, roof members only touching, toggles per
  structure kind, skirting chips, copy/paste rooms, copy floor up, 3D furnishing preview, free beams loading main beams.
- **ง BOQ/prices**: only items in the model; every line needs material and labour; price checkers; sources ว480 labour →
  พาณิชย์จังหวัด → central → neighbouring provinces → orange; สพฐ. book only for สพฐ. jobs (`wanic_obec`); import commerce
  lists from xlsx/csv/docx/pdf (`wanic_province`).
- **จ roads** (items 30–39): pavement design summary «6. สรุปการออกแบบ» required before layers/model; THAI-PAVE workflow
  steps (traffic classes, design CBR percentile); English layer names; ทช./ทล. cross sections; 34 smooth curves + entry
  speed + plain-word curve tables; 35 «ปรับค่ากึ่งกลาง» (fit tangents + arcs, move CL shots N E Z, undo); 36 site check
  from a parcel file (LandsMaps unreachable from the cloud) with rai-ngan-wa and LC-01 PDF with UTM grid; 37 permission
  text on every sheet; 38 no drainage pipes in the road set; 39 no text over text on any sheet, north arrow in a free
  corner, upright station labels, balanced title block; glossary box on every sheet + glossary sheet.
- **Consistency rules (owner, 25 Nov)**: drawings PDF/DXF show exactly what the calc book checked; a changed model must be
  calculated again, every item (stamp + orange banner + exports recalculate); one change updates all — the calc book,
  drawings, BOQ and cutting list count bars with the same functions.
- **Start screen**: «มีเวอร์ชันใหม่» window with the installer download (like ReadWanicn2027 2027.4.11).
- **ฉ**: ฉ1 start screen in 7 languages (ไทย EN ລາວ Tiếng Việt Bahasa Indonesia 简体中文 繁體中文) · ฉ2 PDF import
  (vector → DXF) in the 2D program · ฉ3 A0–A4 paper blocks with the program's own font «เวนิช» (Venit = Charm renamed, OFL).

## 5b. 27 Nov – 1 Dec
- family10 study: fence + sliding gate (`wanic_fence`), roof framing plan with kg/m labels + ridge detail 1:20, simple
  sections, EE riser diagram + load table (`EES.ee_riser_std`).
- Owner's big list (images 211–260, 30 Nov): auto-fix on recalc, soil-decided foundations, footing +2 bars, deflection
  deepening, every slab in the book, wet −0.05 tags, lean-to leaders, cutting-list unit, labels inside the page, AC clear
  of openings, room tints, box-select delete, ปร.4 of unpriced lines, stairs (both rails, 10 cm, every storey, open
  arrival, joined U, straight soffit, 1.00 m landing), porch (`wanic_porch`), joined gutters, steel gable studs,
  «สร้างเพิ่มเติม» buttons (`wanic_free` roofs/footings).
- Full CI list 1 Dec: 436 pass; the one failure (king post on a ridge beam) was stale — test follows the tie decision.
- Still open: luxury bathing room, the owner's own figure, road AI 1970 complete + ทช. set + no N/E lines, LandsMaps
  deed search, launcher 6 more languages, S-09 overlaps, waste pipe outside (item 28).

## 6. Installers built in this period (not published)
- 2026.12.02.1 — run 46854455817, artifact 15590874194 (not published): take-off pages with location plans and pictures, deed site plan (pegs/sides/area/trace, drag the building), stair bars, 135° hooks, free beam fixes.
- 2026.12.02.2 — run 46888417662, artifact 15609512499 (not published). 2 Dec batch: gable board + frame, barge over purlins, purlins flush, full ties, Nordic roof, shed ≤ 10° with full walls, manila L/T tiles + gable-foot fascia, surface conduit wiring (core/wanic_wiring.py), free beams carry the slab, incremental update button, RN29 vs DRR ทถ-2-201, bathroom fixtures clear of windows.
- 2026.12.01.2 — PUBLISHED as the latest release (owner, 1 Dec); runs 46617812610 / 46624855159 failed (exit 139, a Qt flake), 46631855161 artifact, 46649031414 release. Sign-in removed in every program.

| Version | Run / artifact | Notes |
|---|---|---|
| 2026.11.11.1 | run 43021651986 | first RC design + calculation |
| 2026.11.12.1 | run 43147870896 | booklet, truss, steel, grid, purlins, flat slab, lateral, private estimate |
| 2026.11.13.1 / .2 | runs 43411762994 / 43457061167 | QD plan, code checks, screen fitting |
| 2026.11.15.1 | run 43725374411, artifact 14167181144 | upstream sync, speed |
| 2026.11.16.1 | run 43855541826, artifact 14222855838 | P1–P6 |
| **2026.11.25.1** | run 45629906678, artifact 15032262767 (311 MB, expires 2027-02-23) | groups ข–ฉ, consistency rules; first attempt 45606184696 failed 2 tests (old L/4 label; hand check on a footing now combined) — fixed 94ee98c. **Awaiting the owner's test and «อนุมัติเผยแพร่».** |
| **2026.12.01.1** | run 46552964914, artifact 15442189919 (310 MB, expires 2027-03-01) | 30 Nov–1 Dec list; LibreDWG 0.14.8597 release gone → converters from run 45629906678 (now kept 90 days in run 46552964914). First attempt 46552562221 failed on the 404. Not published. |
- 2026.12.02.3 — run 47006324381 (not published): LandsMaps site plan + legal setbacks, round bent rebar with true 135° ties and no clashes, stepped porch-step bars, rafters meeting at the ridge, free beams sized on their own + calc-book page, grass ground layer, wiring on walls/columns, RTK figure.
- 3 Dec (for 2026.12.03.1, not built yet): DXF/DWG plan import (`core/wanic_cadplan.py`): CAD drawings split per plan, rendered as calibrated PDF pages into the PDF import → 3-D model.
- 3 Dec: incomplete-import filler (`core/wanic_import_fill.py`): doors, windows, front door, missing floors, stair, roof/structure/MEP notes; BOQ notes «สร้างเพิ่มเติม ไม่มีในต้นฉบับ».
- 3 Dec: import corrections (`_fix_openings`): off-wall / overlapping / oversize / past-the-end openings, upper-floor doors to the open air → windows; BOQ «ได้แก้ไขให้แล้ว».
- 3 Dec: manila L/T fixes — no small gable inside another wing, ridge to the gable apex, mitred verge/hip caps.
- 3 Dec: จั่วซ้อน redesign — front gable down to the main eave on plates + tie, outside soffit, only on a free end.
- 3 Dec: cap end pieces follow their cap (nordic verge foot, hip tail, ridge gable end); verge caps mitred at the apex; gable rafter's apex plate inside only.
- 3 Dec: «🎬 แสดงอาคาร 4D» — the built model played day by day on the CPM plan (core/wanic_4d.py, core/wanic_4d_view.py).
- 2026.12.03.1 — run 47071774659, artifact 15702874970 (not published): formwork, PDF/DXF/DWG import with completion/fix notes, manila L/T, จั่วซ้อน, cap end pieces, 4D.
- 3 Dec: renewal by user + password bound to หมายเลขเครื่อง (MachineGuid); tools/wanicnsurvey_code.py prints the password.
- 3 Dec: PDF sheet tab (thumbnails, kinds, floors); auto_pick by plan_like run when titles are outlines; reader: empty-square columns, wall-gap bridging, raster room fallback (`_rooms_raster`).
- 3 Dec: «🏗 ก่อสร้างทีละขั้น» — `wanic_4d.sequence` (strict build order, floor by floor), auto-played after a PDF import.
- 3 Dec: pre-check before «คำนวณโครงสร้างใหม่ทุกรายการ» (`core/wanic_precheck.py`): built? complete? cantilever beams/slabs counted; missing made, then calc.
- 3 Dec: «🔎 อ่านค่าจากแบบ» — `core/wanic_ocr.py` (RapidOCR, optional, bundled via spec + CI pip) and `core/wanic_spec_read.py` (sheet codes/scales, piles, footing sizes, beam sections b×h by «mark 1:20» rule, levels → floor_lift/floor_h, fc′/SD); apply_spec sets calc fc/fy_db (auto off, other auto values kept).
- 3 Dec: ข/ค list — lamps out of stair holes (`wanic_mep._out_of_holes`); drift fix in «แก้ให้ผ่าน» (`AU.drift_fix`: columns/stumps +5 cm, beams deeper); combined pile caps (`CF.design_piles`, `AU._combine_piles`, `pile_xy` in `B.pile_points`); stair cutting list was already done 2 Dec.
- 3 Dec: ข list — auto spec read on OK (`PdfPlanDialog.auto_read_spec`, WANIC_SPEC_AUTO in tests); re-read plans at the title-block scale (`PP.reread`/`PP.rescale`); raster rooms snapped to wall/column/grid lines (`PP.snap_rooms`); per-column footing sizes (`SR` footing_at → `PP.footing_labels` → `PP.apply_footing_marks`, best-shift match) and per-size thickness from «F… 1:20» sections; Thai room names via Tesseract tha (`O.thai_lines`, `PP.thai_word`, `PP.name_rooms_thai`; CI installs Tesseract + tha.traineddata into vendor/tesseract, spec bundles it).
- 3 Dec: ค5 slope stability (`core/wanic_slope.py`, Ordinary/Bishop/Janbu, grid + refine search; `SlopeDialog` in the road panel; `slope_design` saved). AASHTO 1993 / PCA not added — 27 Nov decision (AI 1970 + RN29 only).
- 3 Dec: owner «ไม่ยกเลิกงาน 5» → `core/wanic_aashto.py` (AASHTO 1993 flexible SN layered + rigid D; guide examples SN 5.0 / D 9.7≈10) appended to the AI 1970 / RN29 sheet as «ภาคผนวก: ตรวจเทียบ AASHTO 1993». PCA 1984 not written: no source reachable (needs EB109 / THAI-PAVE manual).
- 4–7 Dec: estimate of sizes the drawing does not give (`core/wanic_estimate.py`, wired after `PP.apply_spec`, kind "estimate" in `IF.report`); layers: every kind named (`B.VIEW_KINDS`, `B.VIEW_PARTS` incl. formwork/rebar, `view_key` puts formwork/rebar on their own layer), hide-all / show-all ticks; doors at left/right/middle on short spans (`opening_slots` 5 cm gap fallback); room palette (`B.ROOM_PALETTE`, `pick_room_type`, auto-furnish via `fill_standard_sets(only=)`, new DECOR SB/ALT/SHF/CAR/OCH); recalc inventory popup (`wanic_free.inventory`, `beams_on_free`); BOQ from the shown model (`data["_view"]`, per-member rebar booking `cur`, `Q.line_shown`, `panel.boq_data`); finished road set (`core/wanic_road_finished.py`: layers, lines, signs, guard rail incl. fill ≥ 3 m, guide posts, start/end, take-off, report, KML folder added to the design KML; road panel buttons «🛣 ถนนที่สร้างเสร็จ 3 มิติ (ชุดที่ 2)», «📄 รายงาน + ปริมาณงาน (ชุดที่ 2)»).
- 7–8 Dec: road network (`R.road_network`: Prim MST of the CL pins + `_untangle`, start by START/BOP/POB/SOP code else lowest-numbered leaf, main line = least turn at each fork, added junction pin J1 when a branch squares onto the main line ≥ 0.5 m closer than the main pin; branches analysed from the main design level at the junction; `plugins/wanic_road._network`, `branch_analyses`, `finished_roads`; every road in the 3D set, the report and the KML). Sloped layer edges (`R.layer_polygons(edge_hv)`, `R.rigid_layer` keeps concrete square, crushed-rock shoulder wedge beside a slab, mean-width quantities).
- 7–8 Dec: shed roof of two joined buildings — soffit all round (`skin_z(..., above)`), lower building's walls closed under its roof (`gable_infill` per floor), soffit fixings on sloped soffits. Minimal roofs `mini1..3` (`B.MINIMAL`, `_split_level`, `ensure_carport`). Interior `core/wanic_interior.py` (tray ceiling + LED cove, stair finishes; VIEW_KINDS coffer / led_cove / stair_finish; BOQ lines).
- 8 Dec: window catalogue — 30 sets of the owner's chart (W12–W41: มินิมอล 5, คลาสสิก 5, ลอฟต์ 5, คาเฟ่ 3, บ้านทั่วไป 5, ญี่ปุ่น 4, ทรอปิคอล 3) + W42 arch + W43 round in `CAT.OPENING_TYPES` (keys family / colour / grid / frost / shape); 3D muntins, frame colour, curved frames via `_Boxes.prism` + `_curved_window`; picker grouped by family; BOQ `CAT.grid_length`, `CAT.opening_extras`, frosted glass line.
- 8 Dec: mini2 soffits split by level (`soffit_parts` per level: low part clipped at the step wall, high part runs on under its overhang); the low roof runs under the high overhang to the step wall (roof-clip box of each part trimmed at the cut).
- 8 Dec: mini2 = two independent roofs (`B.split_roof_lines` → `roof_members(data, sub, "frame")` per level, names « · หลังคาสูง/ต่ำ», gutters/soffit/infill once on the full lines; `_split_plates` cuts the wall plates at the step; BOQ roof section looped per level via `Q._RoofPart`, gutters/valley/soffit once).
- 8 Dec: mini2 slot closed (`B.step_closures`: board under the high fascia onto the low sheets, side boards in the verge plane, head board along the step hiding the low roof's rafter/purlin ends; billed as one line); both soffits stop at the step; `split_roof_lines` picks the high roof at the step and places skin pieces near the step by plane.
- 8 Dec: mini2 corners flush (barge plumb cut at fascia face via `_barge_end_planes`, side closures to the fascia face, low barge stops at `step_cut`); licence sign-in by e-mail + owner's password bound to one computer (`sign_in`, `custom_password`, `elsewhere`, `request_n`), launcher `_user_box` with «จำ».
- 8 Dec: auto layer + price on every inserted object (`core/wanic_objprice.py`: `auto_layer` called in `InsertGroupCommand.do` for Layer 0 objects — profile family name / building part / group name; `info_rows` in the tray: qty, provincial material price, ว480 labour, สพฐ. when `obec`); `Q.labour_of` seeds every ว480 code (fixes 2.2.3 coffer labour lost after recompute); minimal set 4 `mini4` (split like mini2, `siding` wood-look infill + step boards, `canopy_member` over ground-floor exterior doors; BOQ lines `B.SIDING_TEXT` 2.2.1, `B.CANOPY_TEXT` 2.1.8).
- 8 Dec: title block «เจ้าของอาคาร» box (`D.frame`, info['owner'], sign line) under เลขที่แบบ; free-standing car port `core/wanic_carport.py` (settings['carport'] none/1/2, asked once in `BuildingPanel._ask_carport` on the first build, combo in the roof group; `layout`/`quantities`/`members`, kind «carport», BOQ external; lawn hole in `wanic_mep.grass_member`); `wanic_objprice.auto_layer` makes no new layer for an instance copy (keeps Paste from rebuilding every placement).
- 8 Dec: BOQ per building — `Q.boq_parts(data)` [(label, data with `_scope` main/carport)], compute filters lines by `CP.TAG`; BoqDialog selector from it, `_save_each` writes one xlsx/csv per building; `S.MARKET_REF` market reference prices merged in `prices_of` (status «อ้างอิง»); car port side (`carport_side` right/left), rebar + wire mesh lines, site plan `_site_carport` (lot/fence include it), sheet `a_carport` «แบบขยายโรงจอดรถ».
- 8 Dec («ทำให้ครบทั้งหมดก่อน»): `CP.checks(data, b_)` → calc Members group «carport» (purlin/beam ASD 0.6Fy + L/defl, column AISC Fa with K 2.1 + wind sway ×4/3, footing soil, uplift FS 1.5) called in `C.analyse`, calc book chapter 8 «โรงจอดรถ» (summary now 9); `CP.bar_pieces` feeds the cutting list (group «โรงจอดรถ») and the BOQ db12/rb6; SIZE «3» 8.50×6.00, column rows every ≤ `BAY` 3.00 m; `Q.parts_summary`/`parts_summary_csv` + `T.parts_summary_xlsx_bytes` → «…_สรุปรายอาคาร»; `_elev_mini4` draws the siding lap lines + door canopies on elevations; `wanic_objprice._generic` prices any solid by its words (steel kg, timber ลบ.ฟ. — no ว480 timber item, concrete ลบ.ม.) or a component by the set; cad `paper_blocks` OWNER field (title block 64 mm).
- 8 Dec (mini look + car port harmony): `settings_of` minimal → tile_color «เทาอ่อน»; ext plaster `MINI_WHITE`, kind «plinth» band `MINI_GREY` 0.45 m, siding `MINI_OAK`, alu frames black; `CP.layout` style shed/gable by `GABLE_HOUSES`, pitch/fascia/colours (`look`) from the house, `profile(L)` with `breaks` (gable ridge), gable beams H 150×75 (`beam_lbl`, `frame_text`), 2 gutters/downpipes; a_carport draws the profile; reference images of the owner are in the transcript (messages 2808, 3470).
- 8 Dec (after 2026.12.08.2): `B.drop_left_behind(floor, rooms)` called in `BuildingPanel.set_rooms` removes fixtures/openings/elec left in a moved or resized room's old box and in no room now; minimal roof kept in the file — `BuildingPanel.data()` stores `B.stored_settings(d)` (raw roof key mini1–4, no "minimal"), `settings_of` still converts to shed for geometry, repairs old files (roof shed + minimal n → mini n) and drops a stale "minimal" for other roofs.
- 8 Dec: transparency is a tick box `BuildingPanel.opacity_chk` «🪟 โปร่งใส» → `transparent(on)` sets the slider to `CLEAR_PCT` 78 (= the rebar view concrete 0.22) or 0; `set_transparency` keeps the tick in step; the opacity row moved to grid row 4 (it overlapped «แสดงไม้แบบ» on row 3), the toggles list to row 5.
- 8 Dec: U stair staggered — `stair_layout` puts the upper flight's foot at L1 + g (one going on the landing) and makes the landing g deeper; the soffits meet the landing soffit on separate lines (owner «ท้องบันไดทะลุกัน»).
- 8 Dec (3-storey test of the owner): stagger reverted; the real bug was `stair_members` anchoring a flight with `d` (runs down to the landing soffit) at its bottom-left — the upper flight sat `tl` too high (concrete over the treads); path z now `z + z0 - d`. `CAT.FIXTURE_ROOMS`/`holds_fixtures` (furnish returns [] elsewhere), `B.fixtures_in_use(floor, stairs, s)` in `elements()` drops fixtures outside those rooms, in stair rooms, furniture over a door way/tall over a window; panel `refit_rooms_at` after place_opening/place_stair/commit_stair (`fill_standard_sets(refit=True)`); bed falls back under a window. `wanic_wiring._indoor_path` routes the main conduit room to room (BFS over rooms sharing a wall) instead of x-then-y across an L courtyard.

- 8 Dec (late): car port question — `_ask_carport` lost the «1 คัน» answer (`{b1:..}.get(box.clickedButton())` missed, saved «none»); the answer is now kept from each button's `clicked` signal (text fallback). L-house roof details: `soffit_parts` split-roof clip keeps band pieces past the cut clear of the other level, `step_closures` span the low roof only, `canopy_doors(E)` = the front entrance only. New `core/wanic_minimal.py`: facade kit pieces/members/quantities, `SETS` D24/D23/D35/D28 (distinct plans and opening styles) and `KITS` (feature window, frame paint, wood tone, slat side, fins, vent, roof colour); `locked(s)` applied in `B.settings_of` when `house_set` and `set_lock` is not False; panel «🔒 ล็อครูปแบบชุด» + set name (`_lock_set`, `_show_set`), `_save_settings` reverts locked keys. BOQ lines per item incl. porch roof steel kg/sheet/soffit/fascia/flashing; `wanic_quantities` window muntin variable renamed `grid_m` (shadowed `bars`).
- 8 Dec (later): sets back to the reference plans/colours (KITS all white/oak/W43/light grey; D23B blue band via `B.band_paint(s)`); new pieces `board` (wood panel behind slats), `ring` (wood ring prisms round W43), `breeze` (white breeze-block pier at the porch back corner); `wanic_porch`: locked set → full-width wood-look steps, no guard rail (lift ≤ 0.75); car port `CP.GAP` 4.50 m wall→floor, setting `carport_gap` (panel spin), `layout()['gap']`.
- 8 Dec: `B.is_parking`, `CARPORT_ABOVE` 0.10 — ground-floor car port rooms: slab drop = lift − 0.10 (S1), level-0 beams on their open edges (not shared with another room) z = −drop; locked sets: porch steps without handrails, tread tiles replaced by the wood-look line (`PO.quantities()['wood_steps']`).
- 8 Dec (extra lines, D23B/D24 high corner): `infill_member` thickness ≥ 0.085 with siding (hides 150 mm tie studs); `gable_infill` dedupes (p0,p1,z0) and stops exterior walls under a split roof at the low roof (`low_`); `step_closures` board (3) spans the walls only with siding, plus low «เชิงชายปิดหัวหลังคาต่ำ» caps in the side overhangs; `soffit_parts` adds the high level's side-overhang soffit beyond the cut; `MN.pieces` fins start t+0.20 off the corner.
- 8 Dec: `step_closures` o-range clipped to the high roof's width too (D28: the low roof is wider; boards stood loose on its sheets).
- 8 Dec: installer 2026.12.08.4 built (run 48184652070, release=false), awaiting «อนุมัติเผยแพร่».
- 9 Dec: set J11 (Muji) in `wanic_minimal`: KITS roof='gable' (locked: gable, roof_mode bbox, pitch 30, overhang 0.6, no siding), `set_settings(code)` used by `set_data` and the panel, `own_canopy(s)` replaces minimal==4 in `active`, `roof_zones`, `soffit_parts`; pieces slats='full' (slats round the window), breeze='front' (2 piers), skirt porch_roof (tile courses, tucked 0.30 under the eave, SKIRT_L 0.90); tile colour เขียวเซจ in `CAT.TILE_COLORS`; BOQ SKIRT_TEXT/SKIRT_STEEL_TEXT/RING_WHITE_TEXT.
- 9 Dec: launcher `launch` sets WANIC_THEME; 3d `views.theme.LAUNCHER_THEMES` (blueprint→slate, light→light, dark→dark, gold→sand, green→light) read first by `saved_theme`; cad `main.LAUNCHER_THEMES` palettes in `_apply_dark_theme`. `pdf_in.convert`: closed filled paths also a solid HATCH (fill rgb) on PDF_FILLS, `Result.hatches`.
- 9 Dec: cad/i18n packs vi id zh-CN zh-TW ru ja ms (maintained false): 87 menu titles + common commands each (source TSV generated in session); the rest falls back to English. `main._init_language` already picks a pack by folder.
- 9 Dec: ReadWanicn2027 `themes.LAUNCHER_KEYS`/`from_launcher()` — WANIC_THEME picks the same theme as the start screen (not released; released separately as readwanicn-v…).
- 9 Dec: DEFAULT_LIB GB1 bot 3-DB12 (2-DB12 failed 14/fy); calc book `advice_page` breaks to a new page before the footer note (y > 234).
- 9 Dec: cad/i18n vi id ms zh-CN zh-TW ru ja now cover all 1,968 strings of `tests/test_i18n_coverage.py::_sources()` (hand-translated in 12 batches; 3D UI translations reused where the English matched). Prompt options keep the English key: a translated option that does not show it gets `(K)` appended (e.g. 是(Y)/否(N)), so `core/i18n/keywords` and `test_i18n_prompt_keys` accept them; LEADER's `sPline` stays `sPline` in Latin-script packs so S/P do not collide.
- 9 Dec: owner photo «หลังคาซ้อนกัน» (mini3 house + car port room = 2 coplanar shed rects): `wanic_roofclip.hidden(..., edge=True)` drops an eave/barge point lying strictly inside another coplanar roof box (was kept when that roof came later); car ramps `wanic_carport.ramps()/ramp_members()/ramp_volume()` (free-standing front edge + parking room drive-in edge, 1:8, ≥0.80 m), BOQ line `RAMP_TEXT`; tests/test_wanic_carport_ramp.py in CI.
- 9 Dec: 3-D grid on the ground `core/wanic_gridlines.py` (members(data) from `B.Grid(E)` xs/ys: dashed strips, bubbles both ends, spacing + overall text via `text3d.build_text_mesh` laid flat), kind «grid» in VIEW_KINDS, setting `grid_3d` (default True, panel check), test_wanic_gridlines.py in CI.
- 9 Dec: ReadWanicn 2027.4.4–4.11 had been developed on branch claude/zen-feynman-ptcfng; 2027.4.12 was published from this branch without them (ว651/ว124/ว78, BOQ takeoff, Excel sheet, 5 languages). Restored: readwanicn2027/, readwanicn-windows.yml, installer/readwanicn2027.iss from that branch + the WANIC_THEME commit re-applied; changelog sections «## ReadWanicn2027 2027.4.x» (the release body is built from them); fix release 2027.4.13. Before a ReadWanicn build always check `git log --all -- readwanicn2027` for work on other branches.
- 9 Dec: ReadWanicn 2027.4.14 (artifact only, not published): `ui.user_box()` under `support_panel()` = launcher `_user_box` (who/หมายเลขเครื่อง/อีเมล/รหัสผ่าน/จำ/ลงชื่อใช้งาน/note); `readwanicn/license.py` gained machine (same WN- number as WANICNSURVEY), user/bound/remember/pw, `sign_in`, `forget`, `password_for`/`custom_password` with product "ReadWanicn2027"; `tools/readwanicn_code.py --user <email> [--word]` prints the password.
- 9 Dec: ReadWanicn ExpiredDialog/LicenseDialog = WANICNSURVEY `_dialog` (หมายเลขเครื่อง, 📋 request_text, email + password + จำ, sign_in; an empty e-mail still takes the old renewal code); `License.expired` includes `elsewhere`; badge «ใช้ได้เฉพาะเครื่องที่ลงทะเบียน».
- 9 Dec: user review «รายการคำนวณยังไม่ค่อยถูก»: `R.beam_depth` (h − cover − stirrup − ½ bottom bar) everywhere (calc, book, end stirrups, advice, deflection); `C.rho_bal`, SDM tension steel capped at 0.75ρb (`cap["over"]`), Vs ≤ 2.1√fc′bd; two-way slab long direction with inner d; `C.footing_struct` (one formula for analyse + calc cards): footing ratio = max(soil, V1, V2, mesh), WSD punching 0.53√fc′; advice `_footing_slab` (+5 cm on shear, mesh spacing). tests/test_wanic_calc_review.py in CI. Not yet built (2026.12.09.3).
- 9 Dec (owner «คิดย้อนหลายๆ รอบ»): load path audit roof→piles→roof on the 2-storey grid (hand total vs footings now < 3 %): reactions from shear-equivalent slab load (`Span.dv*`, `res.reactions_v`, moments still S/3); roof to ring beams by 45° tributary of the top rooms + overhang on outer beams only; walls by overlap with any beam on the line (`wall_U`), walls on a slab with no beam → `wall_on_slab` partition load (also in calc cards via res["wall_on_slab"]); free beam splits rooms into `_parent` panels for the main beams (`slab_U` partial loads); stair weight (flights × width + BS1 − hole slab) to the 4 corners of the room above (`stairs_pre`); upper-floor column check when the mark differs; `STEEL_TABLE` for lipped C. Tests in test_wanic_calc_review.py.
