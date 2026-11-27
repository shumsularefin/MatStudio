# MatScreen Studio — project context (read this instead of exploring)

Desktop app for ML screening of inorganic crystals. The owner is a materials-science student and not a programmer: keep the UI plain-language.
The master roadmap is `BUILD_PLAN.md`. Work only on the work package (WP) you were given.

## Architecture (3 processes, never mix them)
1. **GUI server** `matscreen/app.py`: stdlib `http.server` on 127.0.0.1, pywebview window. It may import ONLY stdlib, `psutil`, `webview`, `matscreen.catalog`, `matscreen.applications`. No numpy or torch: the .exe excludes them.
2. **Engine worker** `matscreen/worker.py`: runs in the engine Python (`%USERPROFILE%\mlip-env\Scripts\python.exe`, Py 3.14, torch 2.14 CPU, mace-torch 0.3.16, sklearn 1.9.1, ase 3.29, pymatgen 2026.9).
   Modes: `python -m matscreen.worker run|scan|doctor|train <arg>`. It talks to the GUI only through stdout lines `@@EV {json}` (types: log, progress, opt, item, result, error, plan, state, done, train_done) and marker files `run_dir/control/{pause,stop}`.
3. **Front-end** `matscreen/web/` (index.html, app.css, app.js, guide.js): vanilla JS, NO CDN, must work offline. It polls `GET /api/status` every 800 ms.

## Key modules
| file | role |
|---|---|
| `catalog.py` | pure-data registries: MLIP_MODELS, TIERS, FAMILIES, ALGORITHMS, tilt names, redox levels |
| `applications.py` | APPLICATIONS (params schema → sliders), GLOBAL_PARAMS, `score(app,row,params,gparams)` → (0–100, reasons) |
| `features.py` | 102 composition features, `element_table()` (data/elements.json), `oxidation_guess` |
| `lite_model.py` | RF gap model on data/matbench_expt_gap.json.gz, cached in `~/.matscreen/models` |
| `descriptors.py` | family guess, tolerance/τ, band edges, SQ limit, element flags |
| `mlip.py` | load_calc, relax (FixSymmetry, 2D mask), eos, rattle_test, md_test, dimensionality, build_perovskite |
| `inputs.py` | structure-file scan/read, formula files, generator |
| `worker.py` | `process(item,cfg,log,prog,out_dir)` → row dict; Progress/ETA; finalize → results.csv/json, report.html, vasp_candidates |
| `modellab.py` | custom composition models → `~/.matscreen/custom_models` |

A result **row** is a flat dict plus nested `mlip{model:{...}}`, `scores{app:{score,why}}`, `flags{}`, `warnings[]`. The UI shows unknown keys automatically in the drawer under "Extra properties" (added in S0).

## Conventions (mandatory)
- Every file read/write uses `encoding="utf-8"`. Windows cp1252 breaks otherwise.
- New science goes in a **plugin** (`matscreen/properties/<name>.py`, see BUILD_PLAN §Contracts). Do not edit `worker.py` for a new property.
- Heavy imports (torch, phonopy…) go inside functions, never at module top level of anything the GUI imports.
- Every number shown to the user needs units, and an uncertainty or warning where one exists. Never present ML output as DFT-accurate.
- Tests: `tests/test_<module>.py`, tiny fixtures from `examples/structures`, each test < 60 s on CPU. Run `python tools/check.py` before reporting done.
- Don't reformat files you don't own. Don't touch `dist/`. Don't download data or models without the owner's OK; list them in your report instead.
- Port 8765 on this PC belongs to the owner's other app (DFT Studio). Test servers use `--port 8790-8799`.

## Commands
- Engine python: `C:/Users/muham/mlip-env/Scripts/python.exe` (call it `$PY`).
- Run app from source: `$PY -X utf8 -m matscreen.app --no-open --port 8791` (then open http://127.0.0.1:8791).
- Headless screening: write `config.json` to a dir, then `$PY -X utf8 -m matscreen.worker run <dir>`.
- Quality gate: `$PY tools/check.py` (pytest + smoke screening vs golden results).
- Rebuild exe: `$PY build_exe.py` (only in Stage 7 or when asked).

## Report format for subagents (≤ 200 words)
`WP id · status (done/blocked) · files changed · tests run + result · open issues · downloads needed`. No code dumps; the integrator reads the diff.
