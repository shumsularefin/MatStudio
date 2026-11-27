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
- S2-A | pending | wp/s2-a | no | Phonons (phonopy + seekpath)
- S2-B | pending | wp/s2-b | no | Elastic tensor (Cij, B/G/E, Pugh, hardness)
- S2-C | pending | wp/s2-c | no | Surfaces & adsorption (OER/HER)
- S2-D | pending | wp/s2-d | no | Battery (voltage, capacity, NEB barrier)
- S2-E | pending | wp/s2-e | no | Defects (vacancy formation, O-vacancy)
- S2-F | pending | wp/s2-f | no | Thermal & thermo (QHA, alpha, Cp, kappa_L)
- S2-G | pending | wp/s2-g | no | Re-wire applications.py to use real properties
- S2-R | pending | - | no | Science review of S2-A..G

## Stage 3 — Data In, DFT Out, Learning Loop
- S3-A | pending | wp/s3-a | no | OPTIMADE + MP API sources + UI
- S3-B | pending | wp/s3-b | no | VASP bridge out (POSCAR/INCAR/KPOINTS/POTCAR) + QE
- S3-C | pending | wp/s3-c | no | VASP bridge in (vasprun.xml/OUTCAR) + parity plots
- S3-D | pending | wp/s3-d | no | Fine-tune MACE on owner's DFT + replay set

## Stage 4 — Visualisation & UX
- S4-A | pending | wp/s4-a | no | 3D crystal viewer (offline WebGL/3Dmol)
- S4-B | pending | wp/s4-b | no | Charts module (Pareto, heatmaps, E-V, phonons, parity)
- S4-C | pending | wp/s4-c | no | Projects, tags, notes, favourites, compare
- S4-D | pending | wp/s4-d | no | Job queue, crash resume, notifications
- S4-E | pending | wp/s4-e | no | Onboarding tour, tooltips, explain, a11y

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
