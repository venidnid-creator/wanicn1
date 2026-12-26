# Repository and module map

## Top level

| Path | What |
|---|---|
| `launcher/` | Start screen «WANICNSURVEY 2027». `launcher.py` (THEMES ×5, `TEXT` in 7 languages + `LANGUAGES` menu, `THEME_NAMES`, CARDS 2D/3D/RC/ROAD, developer panel, stats corner, `_offer_update`), `stats.py` (GitHub release counts, `summary` = WANICNSURVEY tags `v…` only, notes, installer URL, `newer`, `latest_line`), `update_dialog.py` («มีเวอร์ชันใหม่» window), `wanic_license.py` (1 year of use), `wanic_login.py`. Passes `WANIC_LANG`, `WANIC_START_PANEL`, `WANIC_SESSION` to the programs. Spec `launcher.spec` (hiddenimports stats, wanic_login, wanic_license, update_dialog). |
| `cad/` | WANICNSURVEY CAD (2D) — fork of IngeCAD (synced to 0.8.0). Thai i18n `cad/i18n/th/ui.json` (+ es kept complete: a test demands it). WANIC additions: `formats/pdf_in.py` (PDFIMPORT), `core/paper_blocks.py` (A0–A4 frames), `core/ezdxf_patches._register_bundled_fonts`, `resources/fonts/Venit-*.ttf`, plugins `topografia`, `terreno`. Spec `cad/packaging/ingecad.spec`. |
| `3d/` | WANICNSURVEY 3D — fork of IngeTrazo (synced to 0.6.2.1). WANIC plugins `3d/plugins/wanic_*.py` (auto-discovered, `setup(app)`); engineering in `3d/core/wanic_*.py` (never helpers in `plugins/` — they would load as plugins). `3d/core/road/{alignment,tin,profile}.py` must stay **byte-for-byte** the CAD's (`cad/plugins/topografia/…`) — a test compares them; put road additions in `wanic_road.py`. |
| `readwanicn2027/` | ReadWanicn2027 (Thai PDF program), released separately (`readwanicn-v…`, workflow `readwanicn-windows.yml`). Newer 2027.4.x lives on branch `claude/zen-feynman-ptcfng`. |
| `design/WanicnDesign` (branch `claude/awesome-pasteur-y5g1in`) | The owner's other design program; ข12 took ideas from it (rewritten ourselves). |
| `branding/` | Icons, developer photo, QR, fonts (`Charm-*`, `Venit-*` + `Venit-OFL.txt`). |
| `installer/` | Inno Setup script, `release-notes.md` (shown on the Release and in the update window). |
| `docs/WANIC-HANDOFF.md` | Live Thai log — read first, update after every step. |
| `WANIC-CHANGELOG.md` | Changelog per version (Thai, signature block). |
| `.github/workflows/build-windows.yml` | Installer: inputs `version`, `release`; jobs converters (LibreDWG) + windows (pytest of WANIC tests, freeze CAD/3D/launcher, smoke test, Inno Setup, artifact, optional Release). Add every new 3D test file to its pytest list. |

## 3D plugins (dock panels)
`wanic_building.py` ออกแบบอาคาร (`window._wanic_building`: `data()`, `_write(d)`, `refresh`, `build(parts)`, BoqDialog,
DrawingDialog, stale banner `_show_stale`, `recalc_structure`, `calc_note`) · `wanic_rc.py` ออกแบบโครงสร้าง คสล.
(`window._wanic_rc`, 9 steps, `_all_pass` → `B.recalc_all`) · `wanic_road.py` ออกแบบถนน (`window._wanic_road`:
RoadPanel, PavementDesignDialog, ResultsDialog, RoadSheetsDialog, CentreFitDialog, LandCheckDialog) ·
`wanic_takeoff.py` ถอดปริมาณ ปร.1–ปร.4 · `wanic_profiles.py` โปรไฟล์.

## 3D core modules

### Building, model, drawings
| Module | Purpose |
|---|---|
| `wanic_building` | Plan → elements `B.elements(data)` (footings, stumps, columns, beams, slabs, walls, stairs, lib, settings, floors); library marks; roofs; stairs geometry; holes; `struct_stamp` / `calc_current` / `recalc_all` (changed model → calculate again). |
| `wanic_catalog`, `wanic_categories` | Fittings and how each is billed; the 15 หมวดงาน. |
| `wanic_drawings` | The drawing set `D.build_set` (G A S SN EE M BOQ), `Sheet` primitives, `frame` (title column), `dxf_bytes`, `_DXF_SUB` (cp874 mapping), `_bars`, `drawing_area`. |
| `wanic_std_sheets`, `wanic_std_sn`, `wanic_std_ee`, `wanic_std_m` | Sheets like the กรมโยธาธิการ standard sets (A, SN-01..10, EE-01..06, M-01..02). |
| `wanic_struct_sheets`, `wanic_steel_sheets`, `wanic_stair_sheets` | S sheets from the calculation (beam profiles per line, footing/column/slab details), steel and stair details. |
| `wanic_opening_sym` | Door/window swing symbols (one for plan and sheets). |
| `wanic_mep`, `wanic_mep_view`, `wanic_sanitary` | Services per room, septic/grease trap by users. |
| `wanic_roofclip`, `wanic_partprice`, `wanic_tabs`, `wanic_ui`, `wanic_sign`, `wanic_downloads`, `wanic_license`, `wanic_login` | Roof overlap, live part price, panel tabs, safe buttons, the developer's signature, download counter, licence, sign-in. |

### Calculation
| Module | Purpose |
|---|---|
| `wanic_calc` | `basis`, PRESETS SDM/WSD, LIVE_LOADS, OCCUPANCY (no-reduction uses), `solve_beam`, slabs (ACI 318-63 M2), P-M, roof, `analyse(data)`, checkload, load cases DL/LL. |
| `wanic_rc` | Bars `parse_bar`, laps, covers `cover_of`, detailing checks, **`spacing`, `end_stirrups`, `stirrup_count`, `mesh_count`** (the single source of bar counts), grid mode. |
| `wanic_calc_cards`, `wanic_calc_book`, `wanic_calc_view` | Booklet cards (footing `nbar`/`need`, slabs, roof), A4 booklet `make_book`, SFD/BMD drawing. |
| `wanic_advice`, `wanic_fix_view`, `wanic_fail_view`, `wanic_autodesign` | Advice, per-member fix, fail dialog, auto-design until passing (`design_footings` combines overlaps). |
| `wanic_frame`, `wanic_lateral(_view)` | Plane frames + drift; seismic/wind. |
| `wanic_combined`, `wanic_pile(_view)` | Combined footings; piles (2 sizes, capacity). |
| `wanic_fire` | Fire rating requirements, cover set automatically. |
| `wanic_truss(_view)`, `wanic_steel(_view)`, `wanic_purlin(_view)`, `wanic_flatslab(_view)` | Truss, steel H/WF, purlins/rods, flat slab DDM. |
| `wanic_stair`, `wanic_stair_view`, `wanic_stair_auto(_view)` | RC stairs, automatic stairs. |
| `wanic_free(_view)`, `wanic_beamload_view`, `wanic_grid_view` | Free drafting, beam loads/cantilevers/Checkload, grid mode. |
| `wanic_standards` | Whether ว480/ว481/2569 documents are current. |

### Quantities and prices
| Module | Purpose |
|---|---|
| `wanic_quantities` | Government BOQ (`Q.priced`, price gate, missing lines, sources). Bar counts via `wanic_rc`. |
| `wanic_takeoff` | ปร.1–ปร.4, own .xlsx writer `_Sheet`/`_xlsx` (CI has **no openpyxl**). |
| `wanic_cutting` | 10 m bar cutting list (counts via `R.stirrup_count`, `R.mesh_count`). |
| `wanic_schedule(_view)` | CPM + S-curve + installments. |
| `wanic_private_est(_view)` | Private estimate 8 categories. |
| `wanic_std2569`, `wanic_recipes2569`, `wanic_w480`, `wanic_factor_f`, `wanic_moc_codes` | 2569 criteria, recipes, ว480 labour, Factor F ว481, MOC product codes. |
| `wanic_province`, `wanic_obec` | Commerce prices by province (+ neighbours, import xlsx/csv/docx/pdf); สพฐ. book (only for สพฐ. jobs). |

### Roads
| Module | Purpose |
|---|---|
| `wanic_road` | Survey import, CL, PI alignment (`alignment_from_pis`, `fit_radius`), **`smooth_axis`**, **`entry_speed`**, **`fit_centreline` / `apply_fit`**, `analyse` (→ `Analysis` with `hcurves`, `se_plan`, `curve_speed`), superelevation, KML/Google Earth, UTM↔WGS84. |
| `wanic_pavement` | AI 1970, Road Note 29, THAI-PAVE steps (vehicle classes → ADT, design CBR), «6. สรุปการออกแบบ». |
| `wanic_road_sheets` | Road set G PP ST VT SD TS QS (no DR), `curve_rows`, `plain_words`, `_glossary`, `PERMISSION`, key plan. |
| `wanic_road_detail`, `wanic_road_furniture` | SD standard sheets; signs TS (`dr_sheets` kept but not in the set). |
| `wanic_glossary` | Plain-language glossary box on every sheet (`TERMS`, `occupied`, `free_spot`, `add_box`, `glossary_sheet`). |
| `wanic_landcheck` | Site check from parcel files (KML/KMZ/GeoJSON/DXF/CSV), footprint strips, rai-ngan-wa, LC-01 report. |
| `wanic_sitemap` | Site map sheet. |
- `core/wanic_porch.py` — ห้องหน้าบ้าน: open edges, entry steps (risers ≤ 0.175, going 0.30), rails; 3-D/BOQ/plan.
- `core/wanic_fence.py` — fence + sliding gate (settings fence/fence_h/gate_w/fence_sp).
- `core/wanic_free.py` — free/added pieces: beams, columns, walls, **roofs, footings** (`roof_geometry`,
  `added_quantities`, `check_added`); `added: True` → «สร้างเพิ่มเติม».
- `wanic_building`: `gable_studs` (steel box studs), `_downspout_picks`/`downspout_count`, `well_railing(…, next_stairs)`,
  `stair_cols(E, k).beams` + `_on_beam`, `footings_crowd`, `CROWD_GAP`, `LANDING_D`, `STAIR_GAP` 0, `RAIL_INSET` 0.10,
  `E["_data"]`.
- `wanic_autodesign`: `footing_bars` (+`FOOTING_SPARE_BARS`), crowd → piles; `wanic_advice.mark_fixes` deepens beams that
  deflect. `wanic_mep.ac_point` (AC spot clear of openings). `wanic_catalog.bathroom_layout(…, ops=)` turns the set off
  the door. `D.build_missing_prices` (ปร.4). `D.leaders` fits labels inside the page.


## Modules added 1–26 Dec (one line each; read the module's docstring for the owner's words)

### Back-up sheet, take-off pictures (26 Dec)
| Module | Purpose |
|---|---|
| `wanic_backup` | แบ็กอัพชีต: `BK.build(result)` → parts {title, rows, checks, sec, cards, rebar, rollup, totals, dims, mark}; SECTIONS 1–20 pile → roof, REST_TITLE 21 (every other BOQ line whole); checks per BOQ line (descs, sum, boq, waste, ok) and per bar size against `result["rebar_by"]` (± 0.05 m, beam + roof beam together); `card_lines`, `rebar_table`, ROLLUP_GROUP by `ln["group"]`. |
| `wanic_backup_pics` | Qt offscreen pictures 560×230 per card (footing with piles, stump/column ties + section, beam stirrups + section, slab mesh, wall elevation with openings, wall tile strip, opening, stair profile, roof slope, C section with paint line, floor/ceiling grid). |
| `wanic_takeoff.backup_sheet` | Writes the sheet (A4 portrait, `BACKUP_WIDTHS` 6/17/19/34/10/7/13, wrap styles 14–20, `fit_heights`, pictures `PIC_W×PIC_H` 487×200 anchored from the widths, `MAX_CARDS` 12, `ONE_CARD`, `PIC_ONCE`, footer «หน้า &P / &N»). Rows are booked inside `Q.compute` with `bk(sec, item, where, how, qty, unit, line, **dims)`; `_book` is the alias where the roof code shadows `bk`; `rb(label, size, n, piece)` adds bars to the last row with the BOQ's own counts. Grid names: x → 1, 2, 3 …, y → A, B … (no I, O), `Q._grid_at`. |
| `wanic_takeoff_pages`, `wanic_takeoff_pics`, `wanic_takeoff_sketch` | Material page behind every plan, pictures per material, 3-D sketch per BOQ item. |

### Earthquake (16–26 Dec)
| Module | Purpose |
|---|---|
| `wanic_seismic_map` | Ss/S1 by district (816 districts, 70 provinces) + Bangkok basin 10 zones, data `3d/resources/standards/mpy1301_ss_s1.json`; `ss_s1(prov, district)`, `basin_zone`, `basin_values`, `basin_sa`; district picker in `wanic_lateral_view`. Unknown → None, never guessed. |
| `wanic_eq_rc`, `wanic_eq_global`, `wanic_eq_pages` | ACI 318-19 ch.18 IMF/SMF beams/columns/joints on the model; soft storey, torsion, separation, diaphragm, infill out-of-plane; calc-book pages after footing_pages. |
| `wanic_eq_tools(_view)` | Stand-alone tools: shear wall, coupling beam, FRP, steel jacket, LRB, end plate 4E, SCBF brace, ETABS CSV envelope (button «เครื่องมือแผ่นดินไหว…»). |
| `wanic_seismic_detail` | Small-building seismic detailing (DPT manual). |

### Plans, catalogue, import
| Module | Purpose |
|---|---|
| `wanic_public_plans` (+`_data`), `wanic_biz_plans`, `wanic_relief_plans` | 1.1 DPT (103), 1.2 GOV, 1.3 BIZ (21), ข.4 relief houses (55, budgets 200k–400k). `LAYOUTS[code]` = sheet, roof, style, lift, settings, floors [[(name, x, y, w, d)…]] (front = y 0), note, optional prefer/law/check/area. A room with no door fails `G.check` — give it an edge on a hall/terrace. |
| `wanic_minimal`, `wanic_carport`, `wanic_house_furnish`, `wanic_interior` | Minimal set 4, detached car port, plan furniture, tray ceiling/stair finishes. |
| `wanic_pdfplan`, `wanic_cadplan`, `wanic_pdfsym`, `wanic_ocr`, `wanic_spec_read`, `wanic_runs`, `wanic_estimate`, `wanic_import_fill`, `wanic_precheck` | PDF/DXF/DWG import → model, symbols, stroked-text OCR, reading member specs, pipe/wire runs, estimating unreadable sizes, filling missing parts, check before calc. |
| `wanic_gridlines`, `wanic_copies`, `wanic_objprice`, `wanic_rebar3d`, `wanic_formwork3d`, `wanic_wiring`, `wanic_4d(_view)` | Ground grid lines, copied objects priced, layer + price per object, 3-D bars, 3-D formwork, surface conduit, 4D show. |

### Calc extras
`wanic_calc_fbd` (action–reaction diagrams), `wanic_calc_plans` (plans in the book), `wanic_footing_pm` (footing P+M+V), `wanic_pile_advice` (boring log → pile tip), `wanic_precast_catalog` (hollow-core table), `wanic_staad` (.std export).

### Prices
`wanic_shopprice` (shop prices semi-automatic: the shops refuse bots — never bypass), `wanic_province` (สนค. all provinces, nearest first).

### Survey, land, roads
`wanic_landdoc` (deed → pegs), `wanic_landsurvey` (RTK rules), `wanic_satpeg`, `wanic_land_report(_pdf)`, `wanic_site`, `wanic_fieldbook`, `wanic_adjust` (least squares), `wanic_mapping` (projections), `wanic_setout`, `wanic_uav`; roads `wanic_aashto` (1993), `wanic_slope` (THAI-SLOPE step), `wanic_road_vc`, `wanic_road_finished`, `wanic_road_profile_ui`.
