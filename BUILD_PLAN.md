# MatScreen Studio — Master Build Plan (v1.0 → "best possible")

How to use this file: start a session in this folder and say **"Run Stage N of BUILD_PLAN.md"**.
The main model (the **orchestrator**) follows §1 and the stage section. Everything else is delegated.

---------------------------------------------------------------------------------------------------
## 0. Goal and definition of "done"

A free, offline-first desktop app in which a non-programmer can:
1. bring in any inorganic crystal (files, formulas, generator, online databases);
2. get **trustworthy**, uncertainty-labelled properties: stability vs competing phases, electronic class and gap, magnetism, mechanics, phonons, and application-specific quantities;
3. rank candidates for an application, using multiple objectives;
4. hand the best candidates to DFT, then learn from the DFT results (fine-tuning / active learning);
5. do all of this with live monitoring, crash-safe runs, and publication-ready output.

Each stage ends at a **gate**: tests pass, the smoke screening matches golden results, and the owner has reviewed the stage summary. No stage starts before the previous gate passes.

---------------------------------------------------------------------------------------------------
## 1. Orchestration protocol (token- and time-efficiency rules)

### 1.1 Roles
| Role | Who | Model | Does | Never does |
|---|---|---|---|---|
| Orchestrator | main session | Opus | splits work, writes briefs, reviews diffs, integrates, runs gates, talks to owner | writes large modules itself, reads whole files it doesn't need |
| `ms-engine-dev` | subagent | Sonnet | builds one engine plugin / module + its tests | edits files outside its WP |
| `ms-ui-dev` | subagent | Sonnet | builds one UI view/component | touches engine code |
| `ms-test-writer` | subagent | Haiku | fixtures, golden files, test boilerplate, docs/guide text | design decisions |
| `ms-science-reviewer` | subagent (read-only) | Opus | checks physics, units, citations and honesty of a WP's output | edits code |
| `Explore` | built-in | default | locating code when a brief can't name the file | — |

Agent definitions live in `.claude/agents/`. Their `model:` field sets the cost tier.

### 1.2 Token rules
1. **Context once, in files.** `CLAUDE.md` + the WP brief are all a subagent needs. Briefs give exact file paths, interfaces and acceptance tests, so subagents never "explore the codebase".
2. **Contracts before code.** Stage 0 freezes the plugin interfaces (§2). After that, parallel agents write *new files* against the contracts and never edit shared files. No merge conflicts, no re-reading of other agents' work.
3. **The orchestrator reads diffs, not files.** Use `git diff --stat`, then `git diff -- <file>` only where the report flags risk. Never re-read a file just to "verify". Tests are the verification.
4. **Short reports.** ≤ 200 words in the CLAUDE.md format. No code in reports.
5. **Cheapest model that can do the job.** Haiku: boilerplate, docs, fixtures. Sonnet: implementation. Opus: architecture, science review, integration only.
6. **No duplicate work.** When a stage is half done, resume from `PROGRESS.md` (§1.5). Never restart a WP that is marked done.
7. **Small files.** Keep any file under ~400 lines (split `app.js` and `worker.py` in S0), so an agent loads only what it changes.
8. **Generic UI.** Plugins declare their parameters and outputs as schema, and the UI renders them automatically. Most new science then needs **zero** UI code.

### 1.3 Time rules
1. Launch all independent WPs of a stage **in one message** (parallel). Each runs with `isolation: "worktree"` on its own branch `wp/<id>`.
2. Long calculations (benchmarks, training, exe builds) run in the background. The orchestrator integrates other WPs meanwhile.
3. Tests use tiny fixtures: ≤ 20 atoms, MACE-small, float32, `steps ≤ 50`. Full benchmarks run only at the gate, once.
4. Model weights and datasets are fetched once at stage start, after the owner approves the download list, and cached in `~/.matscreen/` or `~/.cache/`.
5. Merge order inside a stage: the WP that others depend on first; leaf WPs in any order. Run `tools/check.py` after each merge, not only at the end.

### 1.4 Brief template (the orchestrator fills this; keep it ≤ 40 lines)
```
WP <id>: <title>            agent: <type>   branch: wp/<id>
GOAL: <one sentence, user-visible outcome>
OWN (create/modify only these): <paths>
READ (if needed): <paths, max 3>
CONTRACT: <which interface in BUILD_PLAN §2 to implement>
SPEC: <bullets: inputs, outputs (row keys + units), params schema, warnings>
REFERENCE VALUES: <known numbers the test must reproduce ± tolerance>
TESTS: tests/test_<id>.py — <cases>; must run < 60 s
DONE WHEN: tools/check.py passes + report in CLAUDE.md format
OUT OF SCOPE: <explicit>
```

### 1.5 State tracking
`PROGRESS.md` (the orchestrator creates it in S0): one line per WP, `id | status | branch | merged? | notes`. Update it after every merge. It is the only thing a fresh session reads to resume.

### 1.6 Owner checkpoints
The orchestrator asks the owner only at: (a) the download list at stage start; (b) the gate summary; (c) a decision with real trade-offs. Everything else proceeds.

---------------------------------------------------------------------------------------------------
## 2. Contracts (frozen in Stage 0)

### 2.1 Property plugin — `matscreen/properties/<name>.py`
```python
PLUGIN = {
  "id": "phonons", "label": "Phonons (dynamical stability)", "group": "Stability",
  "needs": ["relaxed_structure"],          # relaxed_structure | structure | composition
  "after": ["relax"],                      # ordering hints
  "cost": lambda natoms, params: 40 * natoms,     # est. seconds at MACE-medium, 12 threads
  "params": {"supercell": P("Supercell size", 2, 1, 4, 1), ...},   # same schema as applications.P
  "outputs": {"min_freq_THz": ("Lowest phonon frequency", "THz"), "dyn_stable": ("Dynamically stable", "")},
  "default_in_tiers": ["heavy", "ensemble"],
}
def run(ctx) -> dict:   # ctx: atoms, relaxed, calc(model_id), cfg, params, progress(frac, stage), log, control, out_dir
    ...                 # returns flat row keys (prefix with plugin id), may append ctx.warnings, may write files to out_dir
```
The registry `matscreen/properties/__init__.py` auto-discovers plugins. The worker pipeline runs the selected plugins in dependency order. `catalog.PLUGINS_META` (pure data, generated at build time) lets the GUI render params and columns without importing them.

### 2.2 Model backend — `matscreen/models/<family>.py`
```python
BACKEND = {"id": "chgnet", "models": {"chgnet-0.3": {...meta as MLIP_MODELS...}}, "engine": "default"}
def load_calc(model_key, device, dtype): ...      # returns ASE calculator
def capabilities(model_key) -> set: ...           # {"energy","forces","stress","magmom","charges"}
```
`"engine"` names the Python environment. Several engines are allowed (e.g. `default` = mlip-env Py3.14, `py312` = for packages without 3.14 wheels). The worker is already a subprocess, so the pipeline runs each backend in its engine and exchanges structures as extxyz.

### 2.3 Data source — `matscreen/sources/<name>.py`
`search(query:dict) -> list[{id, formula, natoms, meta}]` and `fetch(ids) -> list[(name, Atoms)]`. Used by the Input step and Stage 3.

### 2.4 UI view module — `matscreen/web/js/<view>.js`
`registerView({id, label, icon, group, render(root, store), onStatus(job)})`. `store` holds META, RES and job state. Views never call each other directly; they use `store.emit/on`.

### 2.5 Golden results
`tests/golden/smoke_small.json`: results of the 7 example structures at the Small tier. `tools/check.py` compares keys and values within tolerance (gap ±1e-6, lattice ±0.02 Å, E ±0.01 eV/atom).

---------------------------------------------------------------------------------------------------
## 3. Stages

Legend: **‖** = parallel group (launch together). Est. = orchestrator sessions / wall time with subagents.

### STAGE 0 — Foundation & refactor  (sequential, orchestrator + 1–2 agents · ~1 session)
Nothing else is parallel-safe until this lands.
| WP | Work | Agent |
|---|---|---|
| S0.1 | `git init -b main`, `.gitignore` (dist/, build/, __pycache__, runs), first commit | orchestrator |
| S0.2 | `tests/` + `tools/check.py` (pytest -q, smoke screening, golden compare) + golden file from current behaviour | ms-test-writer |
| S0.3 | Implement contracts §2.1–2.3: `properties/`, `models/`, `sources/` registries; move relax/eos/rattle/md into plugins; `worker.py` → `pipeline.py` + `progress.py` + `export.py` (each < 400 lines). Behaviour must stay identical (golden passes). | ms-engine-dev (Opus for this one) |
| S0.4 | Split `app.js` into `web/js/{core,store,new,monitor,results,drawer,history,lab,models,settings,errors}.js` per §2.4; generic renderer for plugin params/outputs; drawer "Extra properties" section | ms-ui-dev |
| S0.5 | Multi-engine support: `settings.engines{name: python_path}`, doctor per engine, backend→engine routing | ms-engine-dev |
| S0.6 | `PROGRESS.md`, cost model moved to plugin `cost()` | orchestrator |
**Gate 0:** golden smoke identical · UI unchanged visually (screenshot compare of 4 views) · exe still builds.
Order: S0.1 → S0.2 → (S0.3 ‖ S0.4) → S0.5 → S0.6.

### STAGE 1 — Scientific trustworthiness  (‖ 5 agents · ~1–2 sessions)
| WP | Work | Agent | Key detail / reference |
|---|---|---|---|
| S1-A | **Formation energy + energy above hull** plugin | engine-dev + science-reviewer | MP2020 corrections (pymatgen `MaterialsProject2020Compatibility`). Competing phases: offline MP GGA/GGA+U hull snapshot for the chemical system (download needs approval) **or** a MACE-relaxed reference set. Output `Ef_eV_atom`, `E_hull_eV_atom`, `decomposes_to`. Test: SrTiO3 ≈ 0 meV/atom hull, NdCuO3 > 0 (check vs MP). |
| S1-B | **Structure-aware band gap** backend | engine-dev | Option 1: ALIGNN pretrained (JARVIS OptB88vdW + MBJ gaps), in the py312 engine if needed. Option 2: own GBM on MACE descriptors trained on MP gaps. Report PBE-type and experimental-type gaps separately, plus an agreement flag with Lite. |
| S1-C | **Magnetism**: CHGNet backend (magmoms), FM/AFM quick enumeration plugin for TM/RE compounds | engine-dev | Output total moment, per-site moments, `magnetic_ground_state` guess; warn when MACE was used for a magnetic system. |
| S1-D | **Disorder support**: partial-occupancy CIF → ordered supercells (pymatgen `OrderDisorderedStructureTransformation`, enumerate ≤ N) or SQS (icet, if installable) | engine-dev | Choose the lowest-energy ordering by MLIP, report the spread. |
| S1-E | **Applicability domain / OOD**: kNN distance in feature space to training data (Lite) and per-structure MLIP ensemble spread → `confidence` 0–1 shown everywhere | engine-dev | Calibrate on held-out Matbench data; reliability diagram in tests. |
| S1-R | Science review of S1-A…E | science-reviewer | Checks units, signs, corrections, citations, wording of warnings. |
**Gate 1:** benchmark report `docs/benchmarks/stage1.md`: hull classification on ~200 MP materials (precision/recall at 50 meV), gap MAE vs experiment, moments vs MP for 20 magnets.

### STAGE 2 — Property plugins  (‖ 6 agents · ~1–2 sessions)
| WP | Plugin | Method | Outputs |
|---|---|---|---|
| S2-A | Phonons | phonopy + MLIP, supercell, band path (seekpath) | min freq, dynamically stable, phonon DOS/bands (.dat), Debye T, F_vib(300 K) |
| S2-B | Elastic tensor | ±strain set, symmetry-reduced fitting | Cij, Born-stable, B/G/E (VRH), Poisson, Pugh ratio, hardness (Chen model), Debye T |
| S2-C | Surfaces & adsorption (catalysis) | slabs (pymatgen SlabGenerator, low-index), OH*/O*/OOH*/H* adsorption | surface energy, ΔG_H*, OER overpotential via scaling (Nørskov). Replaces the heuristic OER/HER scores. |
| S2-D | Battery | topotactic delithiation/desodiation voltage, ion-hop NEB (ASE NEB + MLIP) | average voltage, capacity mAh/g, volume change %, barrier eV |
| S2-E | Defects | vacancy formation energy (neutral), O-vacancy for oxides | E_vac per site, reducibility index |
| S2-F | Thermal & thermo | quasi-harmonic (from S2-A), thermal expansion; lattice κ via phono3py (optional heavy) | α(T), Cp(T), κ_L estimate |
| S2-G | Re-wire application scores to use real properties when present (OER→η, battery→voltage, thermoelectric→κ_L, stability→E_hull + phonons). Sole owner of `applications.py` this stage; runs after A–F merge. | engine-dev | scores |
| S2-R | Science review of all six plugins + S2-G | science-reviewer | — |

Each plugin declares `default_in_tiers`; it never edits `applications.py` (S2-G does).
**Gate 2:** each plugin reproduces 2–3 literature/MP reference values in tests (e.g. Si C11≈160 GPa, B≈98; MgO phonons stable; Pt ΔG_H*≈ −0.1 eV ±0.15; LiCoO2 ≈ 3.9 V ±0.3).

### STAGE 3 — Data in, DFT out, learning loop  (‖ 4 agents · ~1–2 sessions)
| WP | Work | Agent |
|---|---|---|
| S3-A | **Sources**: OPTIMADE client (MP, OQMD, Alexandria, JARVIS, COD, NOMAD…) + Materials Project API (owner's key, stored locally) → Input step "Online databases" with search filters | engine-dev + ui-dev |
| S3-B | **VASP bridge out**: full input sets (POSCAR, INCAR with ISPIN/MAGMOM/LDAU from MP sets, KPOINTS by density, POTCAR list), plus QE input optional | engine-dev |
| S3-C | **VASP bridge in**: import vasprun.xml/OUTCAR folders → DFT columns next to ML; parity plots ML-vs-DFT | engine-dev + ui-dev |
| S3-D | **Fine-tune MACE on owner's DFT** (mace `run_train` / foundation fine-tune, replay set to avoid forgetting), registered as a new model, auto-benchmark vs base | engine-dev (Opus) |
**Gate 3:** fine-tuned model lowers force MAE on held-out owner data by ≥ 30 % vs base without degrading the MP test set by > 10 %.

### STAGE 4 — Visualisation & UX  (‖ 5 agents · ~1 session)
| WP | Work |
|---|---|
| S4-A | **3D crystal viewer** (bundle 3Dmol.js or a small WebGL viewer offline): input vs relaxed, polyhedra, bonds, cell, supercell, CIF download |
| S4-B | **Charts module** (own canvas lib or bundled uPlot): Pareto front (pick any 2–3 objectives), element-pair heat maps for generator runs, E–V, phonon bands/DOS, parity plots, gap histograms |
| S4-C | **Projects**: project folders, tags, notes per material, favourites, compare 2–4 materials side by side, compare runs |
| S4-D | **Run management**: job queue, resume after crash (skip finished items via cache keyed by structure hash + model + params), scheduled runs, desktop notification on finish |
| S4-E | **Onboarding**: first-run tour, ⓘ tooltips on every parameter (text from plugin schema), "explain this result" panel, accessibility pass (contrast, keyboard), optional localisation scaffold |
**Gate 4:** owner usability check: do a full task from scratch without help.

### STAGE 5 — Intelligence  (‖ 4 agents · ~1–2 sessions)
| WP | Work |
|---|---|
| S5-A | **Multi-objective ranking**: user-weighted objectives + Pareto rank + score-formula editor (safe expression parser) |
| S5-B | **Active learning**: pick the next k candidates for DFT by uncertainty × promise (Bayesian optimisation / expected improvement), loop with S3-C/S3-D |
| S5-C | **Inverse design**: ionic substitution prediction (pymatgen SubstitutionPredictor), prototype enumeration, optional generative model (MatterGen/CrystaLLM-style, if license and hardware allow) → feeds the pipeline |
| S5-D | **Assistant (optional, needs owner's API key)**: natural-language → screening config, "explain this candidate", run summaries |
**Gate 5:** a closed loop on a toy target reaches the known optimum in fewer DFT calls than random selection (simulated with MP data).

### STAGE 6 — Scale & speed  (‖ 3 agents · ~1 session)
| WP | Work |
|---|---|
| S6-A | Batched GPU inference / multiple structures per batch; float32 relax pre-pass → float64 polish |
| S6-B | Parallel worker pool (N processes × M threads), auto-tuned to cores and RAM |
| S6-C | Remote engines: SSH workstation / SLURM cluster submission, results synced back; the GUI stays local |
| S6-D | Model zoo: SevenNet, MatterSim, Orb, eqV2/UMA (fairchem), PET-OAM/PET-MAD; auto-benchmark on the owner's DFT before use |
**Gate 6:** 1,000 perovskites at Medium finish ≥ 5× faster than v1 on the same PC.

### STAGE 7 — Ship  (‖ 4 agents + review · ~1 session)
| WP | Work |
|---|---|
| S7-A | Installer (Inno Setup) with engine auto-setup, code signing, auto-update check, uninstall |
| S7-B | macOS + Linux builds (pywebview on WebKit/GTK), CI (GitHub Actions) running check.py |
| S7-C | Docs: user manual (from Guide), methods + citations page, model/data licence audit (e.g. OMAT-0 = ASL academic), example gallery |
| S7-D | Reproducibility: run card (versions, model hashes, params, seeds), "re-run exactly" button, export publication figures (.dat/.csv for Origin, SVG/PNG) + methods paragraph |
| S7-R | Final `/code-review` + security review (local server only on 127.0.0.1, path checks on /api/file, no shell injection), performance profiling |
**Gate 7 (release):** clean install on a fresh Windows VM, end-to-end task, all benchmarks re-run and published in `docs/benchmarks/`.

---------------------------------------------------------------------------------------------------
## 4. Dependency map
```
S0 ──► S1 (A,B,C,D,E) ──► S2 (A–F) ──► S2-G ─┐
  │                                         ├─► S5 (A,B,C,D) ──► S7
  ├──► S4 (A–E)  (can start right after S0)  │
  └──► S3 (A,B,C) ──► S3-D ─────────────────┘
S6 can run any time after S0 (except S6-D, which needs S1-E).
```
S4 and S3-A/B/C are independent of S1/S2, so run them **as parallel stages** when a session has capacity (e.g. S1 ‖ S4).

---------------------------------------------------------------------------------------------------
## 5. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Engine is Python 3.14; many ML packages (CHGNet, ALIGNN/DGL, fairchem, sevenn, icet, phono3py) may lack 3.14 wheels | S0.5 multi-engine: create a `py312` engine via `uv` when needed; route backends per engine |
| Downloads (MP snapshot, model weights, datasets) need permission and may be large | Stage-start download list for the owner; cache and checksum; offline thereafter |
| Licences (OMAT-0 ASL, some datasets CC-BY-NC) | licence field in every model/data registry entry; warning in UI and run card |
| Scientific over-claiming | science-reviewer on every science WP; uncertainty + confidence on every value; honest Guide |
| Parallel agents editing the same file | strict OWN lists; shared files (`applications.py`, `catalog.py`) have one owner per stage |
| Long tests burn time and tokens | tiny fixtures, MACE-small, float32 in tests; full benchmarks only at gates, in the background |
| Context bloat in the orchestrator | diff-stat review, ≤ 200-word reports, PROGRESS.md for resumption, new session per stage |

---------------------------------------------------------------------------------------------------
## 6. Kick-off prompts (copy into a new session in this folder)
- **Stage 0:** "Run Stage 0 of BUILD_PLAN.md. Follow §1. Create PROGRESS.md."
- **Any later stage:** "Read PROGRESS.md, then run Stage N of BUILD_PLAN.md with parallel subagents per §1.3. Show me the download list first."
- **Resume:** "Read PROGRESS.md and continue the open WPs of the current stage."
- **Single WP:** "Do WP S2-B from BUILD_PLAN.md using the ms-engine-dev agent."
