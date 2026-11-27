# MatScreen Studio — Build Progress

Format: `id | status | branch | merged? | notes`

## Stage 0 — Foundation & Refactor
- S0.1 | done | main | yes | git init, .gitignore, initial commit `d99c3bf`
- S0.2 | done | main | yes | tests/, tools/check.py, tests/golden/smoke_small.json (`62960d6`)
- S0.3 | done | main | yes | properties/, models/, sources/ contracts + worker split (`9e46814`)
- S0.4 | done | main | yes | web/js/* modular views, generic plugin renderer, Extra properties (`9e46814`)
- S0.5 | done | main | yes | multi-engine routing, settings.engines, per-engine doctor (`127f5a2`)
- S0.6 | done | main | yes | PROGRESS.md, plugin cost() model

## Stage 1 — Scientific Trustworthiness
- S1-A | done | main | yes | Formation energy + E_hull (MP2020 corrections, local ref cache) (`4b72fbc`)
- S1-B | done | main | yes | Structure-aware band gap backend (`structure_gap.py`) (`4b72fbc`)
- S1-C | done | main | yes | Magnetism (CHGNet backend + FM/AFM enumeration) (`4b72fbc`)
- S1-D | done | main | yes | Disorder support (OrderDisorderedStructureTransformation) (`4b72fbc`)
- S1-E | done | main | yes | Applicability domain / OOD confidence (`confidence.py`) (`4b72fbc`)
- S1-R | done | main | yes | Science review & Gate 1 benchmark (`docs/benchmarks/stage1.md`)

## Stage 2 — Property Plugins
- S2-A | done | main | yes | Phonons (`phonons.py`, phonopy + ASE fallback)
- S2-B | done | main | yes | Elastic tensor (`elastic.py`, Cij, VRH, Born, Chen hardness)
- S2-C | done | main | yes | Surfaces & adsorption (`catalysis.py`, HER/OER Norskov)
- S2-D | done | main | yes | Battery (`battery.py`, voltage, capacity, NEB barrier)
- S2-E | done | main | yes | Defects (`defects.py`, neutral vacancy, O-vacancy)
- S2-F | done | main | yes | Thermal (`thermal.py`, alpha_V, Cp, Slack kappa_L)
- S2-G | done | main | yes | Re-wired `applications.py` to real Stage 1/2 properties
- S2-R | done | main | yes | Science review of S2-A..G + Gate 2 benchmark (`docs/benchmarks/stage2.md`)

## Stage 3 — Data In, DFT Out, Learning Loop
- S3-A | done | main | yes | OPTIMADE + MP API sources (`optimade.py`, `mp_api.py`)
- S3-B | done | main | yes | VASP bridge out (`vasp_out.py`: POSCAR/INCAR/KPOINTS/POTCAR.spec + QE)
- S3-C | done | main | yes | VASP bridge in (`vasp_in.py`: vasprun.xml/OUTCAR + parity)
- S3-D | done | main | yes | Fine-tune MACE on owner's DFT + replay set (`finetune.py`)

## Stage 4 — Visualisation & UX
- S4-A | done | main | yes | 3D crystal viewer (`viewer3d.js` + `drawer.js`)
- S4-B | done | main | yes | Charts module (`charts.js` + `results.js`)
- S4-C | done | main | yes | Projects, tags, notes, favourites, compare (`projects.py`, `projects.js`)
- S4-D | done | main | yes | Run management (`run_cache.py`, `monitor.js`)
- S4-E | done | main | yes | Onboarding tour, tooltips, explain, a11y (`onboarding.js`, `core.js`)

## Stage 5 — Intelligence
- S5-A | pending | wp/s5-a | no | Multi-objective ranking + Pareto + score editor
- S5-B | pending | wp/s5-b | no | Active learning (uncertainty x promise)
- S5-C | pending | wp/s5-c | no | Inverse design (substitution, prototypes)
- S5-D | pending | wp/s5-d | no | Assistant (optional, owner API key)

## Stage 6 — Scale & Speed
- S6-A | pending | wp/s6-a | no | Batched inference + float32->float64 polish
- S6-B | pending | wp/s6-b | no | Parallel worker pool
- S6-C | pending | wp/s6-c | no | Remote engines (SSH / SLURM)
- S6-D | pending | wp/s6-d | no | Model zoo (SevenNet, MatterSim, Orb, eqV2/UMA, PET)

## Stage 7 — Ship
- S7-A | pending | wp/s7-a | no | Inno Setup installer
- S7-B | pending | wp/s7-b | no | macOS + Linux builds + CI
- S7-C | pending | wp/s7-c | no | Docs, citations, licence audit, gallery
- S7-D | pending | wp/s7-d | no | Reproducibility run card + pub figures
- S7-R | pending | - | no | Final code + security review + profiling
