# Engineering and drawing conventions (keep consistent)

## The single-source rules (owner, 25 Nov 2026) — never break them
1. **Drawings follow the calc book.** What passed in the calculation is exactly what the S sheets (PDF and DXF — one
   list of `Sheet.items`) show: same bars, counts, spacings, written the same way.
   - Spacing text: always `wanic_rc.spacing(s)` (0.125 stays «0.125», 0.2 → «0.20»). Never `f"{s:.2f}"`.
   - Beam end stirrups: `wanic_rc.end_stirrups(spec)` → (2h, min(s, d/4) rounded down to 2.5 cm, ≥ 5 cm) — the calc
     check text, S-08 beam detail («2h @e · กลางช่วง @s») and the beam profiles all use it.
   - Beams: every top/bottom bar of the spec runs the whole span; sections at L, M, R show the full counts (as the
     booklet's L/M/R table). No L/4, L/5 cut-offs.
   - Footings: the booklet reports the bars the drawing shows `nbar = mesh_count(width, s)` and fails when
     `nbar < need`; S-09 draws that many and writes «(nx×ny เส้น)».
2. **One change updates all.** Bar counts come only from `R.stirrup_count(L, spec)` and `R.mesh_count(width, s)` —
   in the calc book, the drawings, the BOQ (`wanic_quantities`) and the cutting list (`wanic_cutting`). Never a local
   formula. Test: `test_one_change_updates_the_calc_the_drawings_the_boq_and_the_cutting_list`.
3. **A changed model is calculated again, every item.** `B.struct_stamp(data)` fingerprints everything but prices,
   schedule, province (`B.NOT_STRUCTURAL`); `B.recalc_all` stamps `data["calc_stamp"]` only when every member passes;
   the building panel shows the orange banner + «🔄 คำนวณโครงสร้างใหม่ทุกรายการ»; drawing export, BOQ export and the
   calc book recalculate first (`panel.calc_note()`); failing items are reported in the export message.
4. **Every sheet explains its terms** for lay readers (`wanic_glossary`): box where nothing is drawn, else a pointer in
   the bottom margin; one G sheet for the whole set. New technical words on a sheet → add to `TERMS`. Tables of
   curves etc. also get plain sentences (`RS.plain_words`).
5. **No text over text** on any sheet (test `test_no_text_over_another_on_any_road_sheet`; text angles −90…90°).
6. **Permission text** «การนำข้อมูลไปใช้จะต้องได้รับอนุญาตจากเจ้าของพื้นที่แล้วเท่านั้น» bottom right of every road
   sheet (`RS.PERMISSION`), in the LC-01 report and above the title block of the paper blocks.

## Units and basis
- kg, m (cm for sections), ksc = kg/cm²; concrete 2,400 kg/m³.
- Basis defaults (`wanic_calc.DEFAULTS`): SDM วสท. 011008, U = 1.4D + 1.7L, φ 0.90/0.85/0.70; fc′ 240, SD40 4000,
  SR24 2400, SS400 Fy 2450; LL by กฎกระทรวง 2566 (house floor 200), roof 30, finish 50, wall 180, soil 10 t/m², pile 8 t.
  WSD option = ข้อบัญญัติ กทม. 2522. LL reduction (กฎกระทรวง 2566 ข้อ 13) never for the ข้อ 14 uses (`C.OCCUPANCY`).
- Steel/timber roof and structural steel: AISC ASD. Slabs: ACI 318-63 Method 2. Flat slab: DDM, punching 1.06√fc′ b0 d.
- Lateral: มยผ. 1301/1302-61 by province (ข5), wind มยผ. 1311-50; frames + drift (`wanic_frame`).
- Fire: กฎกระทรวง 2566 ข้อ 21–24 + ประกาศ มท. 2567 ตาราง 17–18; column cover set automatically.
- Covers `R.COVER` = footing 0.075, stump 0.040, column 0.035, beam 0.030, slab 0.020 (fire may raise column cover).
- `tools/verify_hand_calc.py` compares the program with textbook hand formulas — keep it passing
  (`tests/test_wanic_hand_verify.py`); it checks single footings (`combined_footings = []`).

## Drawings
- Sheets are `D.Sheet` items in paper mm; PDF via `plugins.wanic_building.render_pdf`, DXF via `D.dxf_bytes` (ANSI_874).
- Characters outside cp874 must be mapped in `D._DXF_SUB` (− « » √ Δ ≥ ×…; √ Δ ≥ as AutoCAD `\U+XXXX`). Test with
  `D.dxf_text(t).encode("cp874")`.
- `render_pdf` fonts switch off `calt`/`case`/`liga` so a PDF of ours reads back as characters (PDFIMPORT).
- Title column `D.frame` (all programs): header centred, one-line names centred, sign lines with the title at the end.
- Road set (`RS.build_road_set`): G (with glossary sheet) PP ST VT SD TS QS — **no DR** (owner, item 38).
- Fonts: Thai fonts in programs; the 2D paper blocks use «เวนิช» (Venit = Charm renamed, OFL; ship `Venit-OFL.txt`).

## Roads
- Surveyed axis → `smooth_axis` (true arcs every 1 m); PI design `alignment_from_pis(step=1)`; `fit_radius` refines the
  4 % grid by golden section to the designer's round radius.
- Entry speed V = √(127 R (e + f)), f by ทถ-2-104, rounded down to 5 km/h, ≤ 120.
- «ปรับค่ากึ่งกลาง»: `fit_centreline` (Douglas-Peucker at several tolerances, least-squares tangents, the fewest PIs
  within 1.25× the best RMS + 0.01, refit without shots > max(1 m, 3·RMS)); CL shots moved N E onto the line, Z by the
  ground slope; the panel keeps the fitted axis and its PIs.
- Pavement: the design must give «6. สรุปการออกแบบ» before the layer table or the 3D model.
- Site check: parcel files only (no live LandsMaps); footprint toe-to-toe or ROW width, strips clipped by
  Sutherland–Hodgman; rai-ngan-wa 1600/400/4 m²; LC-01 with UTM grid, zone, key-point coordinates.

## Data in the building document
`data["calc"]`, `["grid"]`, `["truss"]`, `["steel"]`, `["purlin"]`, `["flatslab"]`, `["lateral"]`, `["private_est"]`,
`["beam_loads"]`, `["cantilevers"]`, `["combined_footings"]`, `["schedule"]`, `["obec"]`, `["calc_stamp"]`,
`["calc_at"]`, prices `["prices"]`, `["price_src"]`, `["labour"]` — always write through `bp._write(d)`.

## Back-up sheet (26 Dec, owner)
- One row per piece where it stands (grid name «B-3», «A-1 → B-1 ชั้น 2»), the arithmetic written out, and the quantity
  the BOQ uses — the sum of the rows must equal the BOQ net line (check ✓ / ✘). Bars per piece with the BOQ's own
  counts (`R.stirrup_count`, `R.mesh_count`), checked against `rebar_by`. Never a quantity the BOQ does not have.
- A card per member type with a plain picture for people without a trade background (owner: «สื่อสารได้ เข้าใจตรงกัน»).
- Printable on A4 portrait: text wraps inside its cell, rows grow to fit, pictures fit columns B–D, page numbers;
  a check row lists the first item «และอีก n รายการ», not every name.

## Engineering handouts and standards
- Newest document wins; an old one not cancelled is used as amended; a cancelled one is dropped (owner 26 Dec).
- Handout values go into the program only where no newer law/standard covers them (e.g. weights of sarking, tile,
  ceiling; sag-rod spacing); where a law covers it (wind, seismic) keep the law and say so to the owner.
- No guessed values: prices, law values, chart readings and tables come from a source in hand or stay empty («ยังไม่มีราคา»).
- Drawings: no text outside the frame (keep_inside runs on every sheet); column lines closer than 0.25 m are one line (merge_close_lines) except DPT/GOV layouts.

- Covering rules (27 Dec): C.COVER_RULES slope = recommended (warn), C.COVER_MIN_PITCH = least slope (fail); spacing over the maker's fails. Car port sized to AU.CARPORT_USE 0.90. Main cable ≥ EE.METER_MAIN for the meter. L-notch rafter cantilever only up to C.NOTCH_MAX 2.0 m.
- Every model kind must be in core/wanic_boq_review.MODEL_BOQ_WORDS (kind → words of its BOQ line; None = by the part's own name). A new kind without a BOQ line fails «วัสดุในโมเดลครบใน BOQ» and tests/test_wanic_boq_every_material.py.
- Whole-building checks (28 Dec): EX.fails(data) is part of the verdict — the cover says «ผ่านทุกรายการ» only when no member fails and EX.fails is empty; AD.design runs EX.fix. A matched price outside ×/÷5 of S.SAMPLE_PRICES is dropped (PV.plausible) and named «ราคาผิดปกติ», never used. DXF: D.dxf_bytes prunes unused layers; D.dxf_r2010 gives the R2010 copy.

## Dome and boxing camp (28–29 Dec)
- One engine for arched trusses: wanic_dome.design (data["dome"], or the boxing camp's dome_params when the dome is off). Members group «dome»; the BOQ tag is DM.title(d) («โดมคลุม…» / «ค่ายมวย (โครงถักโค้ง) …»).
- The portal frame (wanic_boxing): wanic_frame.solve, pinned bases, ASD D+L / 0.75(D+L+W) / 0.6D+W, beam_column (Kx 2.0, Cb 1.75 for the column), drift H/150, rafter L/180, footing sliding μ 0.45 FS 1.5. Members group «boxing»; BOQ lines tagged «ค่ายมวย», BOQ part scope «boxing».
- Bags hang from their own rail on posts (never from the roof): 50 kg × 3 impact.

## Roof spacing and zoning (29 Dec)
- Rafter/purlin spacing: AD.roof_spacing tries rafters 0.60–1.20 m (≤ cover rule, ≤ MINI_RAFTER_SP on minimal sets) × purlins 0.80–1.50 m on sheets (battens fixed on tiles); each with roof_fixes/roof_economy; keeps the lightest pair where every roof member passes.
- Zoning data: resources/standards/zoning_<province>.json {documents, plan_zones{doc id: [...]}, env_zones{doc id: [...]}}; user additions in %LOCALAPPDATA%/WANICNSURVEY/zoning_user.json. Never decide a document's extension: past its term → «หมดอายุ — ตรวจ».

## Pipes and the structure (29 Dec)
- No pipe passes through a column, stump, footing or beam: horizontal runs go round with 90° elbows (`wanic_mep.round_structure`), ceiling-void runs sit under the deepest beam of that floor (`under_beams`), risers keep clear of every beam line.
- An open gable with fascia and overhang ≤ 0.60 m has no rafter at the overhang edge; the barge board closes the purlin ends and meets the eave fascia at both corners.
- Fittings are clamped inside their room (`wanic_catalog.inside`).
