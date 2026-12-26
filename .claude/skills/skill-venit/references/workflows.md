# How to work — tests, screenshots, installers, gotchas

## Tests
- 3D (fast, headless): `cd 3d && QT_QPA_PLATFORM=offscreen python3 -m pytest -q -p no:cacheprovider tests/test_wanic_<x>.py`.
  Run in small sets (a Bash call times out after 2 min; long sets go in the background + `Monitor` on the log).
- **Before an installer: the workflow's whole list** (112 files, ~1,200 tests, ~75 min, 26 Dec), from `3d/`:
  `grep -o "run_tests_apart.py -j 3 .*" ../.github/workflows/build-windows.yml | sed 's/run_tests_apart.py -j 3 //' > $SP/wf_tests.txt`
  then `QT_QPA_PLATFORM=offscreen python3 -u ../tools/run_tests_apart.py -j 3 $(cat $SP/wf_tests.txt) > $SP/full_run.log 2>&1`
  as a background command (the harness notifies when it ends); the last line reads «112 files, n with failures: …».
  Rerun only the failing file after a fix. Do not edit core code while it runs. Add every new test file to that line.
- 2D before an installer (only if cad/ changed): `cd cad && pytest tests/test_topografia*.py tests/test_terreno*.py tests/test_windows_ready.py`.
- Scratch scripts run from `3d/` with `PYTHONPATH=.`; the shell's cwd resets to the repo root — use absolute `cd`.
- A sweep over many designs (e.g. every public layout through `G.house_data` + `AU.design`): write a script in the
  scratchpad that appends one JSON line per code, start 3 processes in the background, wait with an until-loop.
- 2D: `cd cad && QT_QPA_PLATFORM=offscreen python3 -m pytest -q -p no:cacheprovider tests/…`. New UI strings need Thai
  **and Spanish** entries (`cad/i18n/{th,es}/ui.json`) — `test_i18n_coverage` fails otherwise.
- Start screen: `3d/tests/test_launcher_*.py`.
- Any button that opens a modal `exec()` must skip it when `WANIC_OFFLINE` is set (tests set it) — otherwise the
  every-button test hangs forever.
- MainWindow (2D) in tests: `win.new_document()` first; set `win.document.dirty = False` before `close()`.

## Screenshots (for the owner's approval)
- Scripts live in the scratchpad (not the repo). Apply the theme (`views.theme.apply_theme(app)`), set
  `WANIC_OFFLINE=1`, exit with `os._exit(0)`.
- Sheets → PDF with `plugins.wanic_building.render_pdf`, then `pdftoppm -r 90..150 -png` (crop with `-x -y -W -H`).
- The 2D canvas needs OpenGL — offscreen it stays blank: show a DXF rendered with ezdxf + matplotlib instead (Thai text
  shows as boxes there; say so) and menus via `w._menu_bar` (the CAD uses its own QMenuBar).
- Fonts for container screenshots: Thai tlwg (Garuda, Loma), Chinese `wqy-zenhei`, Lao `apt-get install fonts-lao`.
- Launcher screenshots: `XDG_CONFIG_HOME` to the scratchpad, patch `StartWindow._fetch_stats`.
- Always send screenshots with `SendUserFile` and wait for «อนุมัติ» before an installer.

## Installer (never a Release unless the owner orders)
1. Add the version to `WANIC-CHANGELOG.md` and `installer/release-notes.md` (Thai, ends with the signature line).
2. Dispatch with `gh api` REST (the GitHub MCP tools and `gh` porcelain are gone; GraphQL is refused):
   `gh api -X POST repos/venidnid-creator/wanicn1/actions/workflows/build-windows.yml/dispatches -f ref=claude/youthful-pascal-ctgtr0 -f "inputs[version]=YYYY.MM.DD.N" -F "inputs[release]=false"`;
   run id: `gh api "repos/venidnid-creator/wanicn1/actions/workflows/build-windows.yml/runs?branch=claude/youthful-pascal-ctgtr0&per_page=1" --jq '.workflow_runs[0].id'`.
3. Wait with a background loop on `gh api repos/…/actions/runs/<id> --jq .status` every 2 min (a build ≈ 1–1.5 h);
   artifacts: `gh api repos/…/actions/runs/<id>/artifacts`. On failure read the job log
   (`gh api repos/…/actions/runs/<id>/jobs`, then `…/actions/jobs/<job>/logs`), fix, retest locally, rebuild.
   Versions: today's date + N; check history.md for the last N used.
4. On success list the artifacts; tell the owner the link `https://github.com/venidnid-creator/wanicn1/actions/runs/<run>`
   → Artifacts → `wanicnsurvey-setup-<version>` (zip with the .exe, kept 90 days); record run/artifact in the handoff.
5. Publish only on «อนุมัติเผยแพร่»: re-run with `"release": true` (or push tag `v<version>`).
- New Python dependencies: add to `cad/requirements.txt`/`3d/requirements.txt`, the `pip install` line of
  `build-windows.yml`, and the PyInstaller spec `hiddenimports` (e.g. `pymupdf` for PDFIMPORT).
- Bundled data (fonts etc.) for the 2D program go under `cad/resources/` (the spec ships the whole folder).

## 3-D screenshots (cloud)
- Needs Qt system libs (libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libxcb-* libxkbcommon-x11-0
  libgl1-mesa-dri) + `pip install -r 3d/requirements.txt` — the environment's setup script does this (1 Dec).
- Script (keep in the scratchpad): MainWindow under `xvfb-run -a -s "-screen 0 1600x1000x24"`, `B.build(d, parts)`,
  optional name FILTER (hide «ผนัง», «ฉาบ», «กระเบื้อง», «ครอบ», the group named «หลังคา»), insert with
  `CompoundCommand([InsertGroupCommand(g)…])`, `vp.camera.place(V(eye), V(target))`, `vp.grabFramebuffer().save()`,
  `os._exit(0)`. Panel widgets: `BuildingPanel(tests.test_wanic_building._App(Scene()))`, `widget.grab(rect)`.
- A pre-existing failure: check it at an older commit with `git worktree add <dir> <sha>` before blaming new work.

## Git
- Commit after every piece with a clear English message ending with the session's attribution lines; `[skip ci]` while
  awaiting approval. Push `git push -u origin claude/youthful-pascal-ctgtr0`. No model names in commits/artifacts.
- A stop hook insists on a clean tree: commit + push before ending a turn.

## Network/environment (cloud session)
- Blocked hosts so far: engfanatic.tumcivil.com (owner declined to allow — do not ask again), landsmaps.dol.go.th
  (built the file-based site check instead). Package registries and apt work.
- Upstream sync (IngeCAD/IngeTrazo): 3-way `git merge-file` against the tag recorded in NOTICE.md; for files added on
  both sides (Thai i18n) keep ours key by key and fill missing keys from upstream.

## Files and privacy in this public repo
- The owner's uploads, house PDFs, standards and price PDFs stay in the scratchpad — never committed.
- Handouts marked «TumCivil.com Training Center» and screens of commercial programs (Design Pro / SM2026 …) are
  engineering references only: write our own code from the standards, never copy their UI, text or code, never repeat
  e-mail addresses, bank accounts or phone numbers seen in images.
- Sites that refuse automated access (403, bot walls, TLS reset, robots disallow): do not bypass; ask the owner to upload.

## Writing to the owner
- Thai, short, concrete: what was done, numbers, what is not yet verified, then «ขออนุมัติ» and the next planned item.
- When a request is ambiguous, ask with `AskUserQuestion` (options with a recommended first); when a decision is the
  owner's (licence/font choice, publishing, stricter blocking), ask — otherwise proceed.
- When asked «ทำครบหมดแล้วใช่ไหม»: answer honestly in two lists — done (with numbers) and not done / not verified
  (with the reason) — never a bare «ครบ». Name what waits for the owner (approval, files).
- End a turn that needs his decision with one short question; buttons in Thai, ≤ 24 characters.
