# MatScreen Studio — User Manual

> **Who this guide is for:** Materials-science students and researchers who want to screen inorganic crystals with machine learning (ML) without writing code.

---

## 1. What MatScreen Studio Does (and Doesn't Do)

MatScreen Studio takes crystal structures or chemical formulas, predicts their physical and chemical properties using machine-learning models, and ranks candidates for an application you choose (such as solar cells, catalysts, batteries, or thermoelectrics).

```
Thousands of ideas  →  Lite (seconds)  →  Small / Medium (minutes)  →  Heavy / Ensemble (hours)  →  Few top candidates  →  VASP / DFT
```

> [!IMPORTANT]
> **Honest ML:** MatScreen Studio **never replaces DFT** (Density Functional Theory). Use ML screening for **trends, filtering, and ranking** — then confirm your shortlist with DFT (e.g., VASP). Every number in the app is shown with units and, where available, an uncertainty or confidence warning.

---

## 2. Quick Start (2 Minutes)

1. Open **New Screening** in the left sidebar.
2. Under **Step 1 (Inputs)**, click **Load the example structures** in the welcome box.
3. Under **Step 3 (Application)**, choose an application — for example, *Solar-cell absorber*.
4. Under **Step 4 (Calculation tier)**, choose **Small**.
5. Click **Start screening** (or press `Ctrl + Enter`).
6. Watch the **Live Monitor** for progress, estimated time remaining (ETA), CPU usage, and live logs.
7. When finished, **Results** opens the ranked table. Click any row to open the detail drawer with full properties, 3D structure view, and the exact reasons behind its score.

---

## 3. Inputs (Step 1)

You can bring materials into MatScreen Studio in four ways:

| Input Mode | When to Use It | What You Get |
|---|---|---|
| **Structure files** | You have `.cif` files (Materials Project, COD, ICSD, VESTA) or VASP files (`POSCAR`, `CONTCAR`, `vasprun.xml`). Works for bulk crystals, 2D monolayers, interfaces, alloys, etc. | Full pipeline: composition descriptors + ML-relaxed structures, lattice parameters, density, hull stability, mechanics, and plugins. |
| **Formula list** | You only have chemical formulas (upload a CSV with a `formula` column, or paste text). | Composition-based band gap, metal/semiconductor/insulator class, descriptors, and application scores. For `ABX3` formulas, you can also auto-build 3D perovskite structures and relax them. |
| **Generator** | You want to explore an entire chemical family, e.g. `{A}{B}O3` with `A = La, Nd, Sr` and `B = Ti, Cu, Fe`. | A combinatorial library (with optional charge-balance filtering), screened like a formula list. |
| **Online databases** | You want to pull structures directly from public databases without leaving the app. | Search and import structures via **OPTIMADE** (Materials Project, OQMD, Alexandria, JARVIS, COD, NOMAD) or the **Materials Project API** (using your personal API key, stored locally). |

---

## 4. Calculation Tiers (Step 4)

Choose a tier based on how many candidates you have and how much time you want to spend:

| Tier | Models & Plugins Included | Typical Speed (20–40 atoms, 12-thread CPU) | Best For |
|---|---|---|---|
| **Lite** | Composition-only Random Forest band-gap model + applicability-domain confidence + physics descriptors. No crystal structure needed. | ~0.05 s / material | Filtering 1,000–10,000+ formulas in seconds. |
| **Small** | Lite + fast structure relaxation with **MACE-MP-0 small** (`fmax = 0.05` eV/Å, max 300 steps) + disorder ordering. | ~10 s / structure | Quick structural screening of hundreds of CIFs. |
| **Medium** | Lite + **MACE-MP-0 medium** tight relaxation (`fmax = 0.02` eV/Å, max 500 steps) + Equation of State (bulk modulus) + formation energy & hull + magnetism + structure-aware band gap. | ~1 min / structure | Shortlisting dozens of candidates with stability and bulk properties. |
| **Heavy** | Lite + **MACE-MPA-0 medium** (trained on 12M structures), very tight relaxation (`fmax = 0.01` eV/Å, max 800 steps), relaxed-ion E–V curve, symmetry-breaking rattle test, plus elastic tensor, phonons, catalysis, battery, defects, and thermal plugins. | ~3–5 min / structure (more with heavy plugins) | Deep characterisation of your top 5–20 candidates. |
| **Ensemble** | Runs **three independent models** (`MACE-MP-0 medium`, `MACE-MPA-0 medium`, `MACE-OMAT-0 medium`) + NVT molecular dynamics. Disagreement between models is flagged as uncertainty. | ~10–20 min / structure | Final sanity check before submitting to VASP/DFT. |

> [!TIP]
> **GPU acceleration:** If you have an NVIDIA CUDA GPU, switch **Device** from `cpu` to `cuda` in **Advanced** settings for a 5–20× speedup. Use `float64` precision for final relaxations and `float32` for fast exploratory passes.

---

## 5. Property Plugins & Key Parameters

Each calculation step is modularized as a **plugin**. You can toggle plugins and adjust their parameters in **Step 4 → Advanced**:

### Core Structure & Stability
- **Structure relaxation (`relax`):** Optimizes atomic positions and (optionally) cell parameters.
  - `fmax` (eV/Å): Stops when the largest force on any atom falls below this threshold (equivalent to VASP `EDIFFG = -fmax`).
  - `Keep symmetry`: Preserves the starting space group (like VASP `ISYM`). Turn off to allow symmetry breaking.
  - `Relax cell`: Optimizes lattice vectors and angles (like VASP `ISIF = 3`).
  - **2D mode:** Automatically locks the vacuum axis for slabs and monolayers so the vacuum gap does not collapse.
- **Disordered structure ordering (`disorder`):** Detects partial occupancies in CIFs, enumerates ordered supercells, and picks the lowest-energy ordering.
- **Formation energy & hull (`formation_energy`):** Computes $E_f$ and energy above the convex hull ($E_{\text{hull}}$) using MLIP energies with optional MP2020 anion corrections.
- **Symmetry-breaking rattle test (`rattle`):** Randomly displaces atoms and relaxes without symmetry; if energy drops significantly, the high-symmetry phase is unstable.
- **Molecular dynamics (`md`):** Short NVT simulation at a target temperature (default 300 K) to check thermal stability via atomic RMSD.
- **Applicability domain & confidence (`confidence`):** Reports a `0–1` confidence score and out-of-distribution (`OOD`) warning based on distance to training data.

### Electronic, Magnetic & Functional Properties
- **Structure-aware band gap (`structure_gap`):** Estimates both PBE-type and experimental-type band gaps from the relaxed structure and flags agreement with the Lite model.
- **Magnetism (`magnetism`):** Uses spin-aware potentials (such as CHGNet) or FM/AFM ordering checks to estimate total/per-site magnetic moments ($\mu_B$) and ground-state ordering.
- **Elastic tensor & mechanics (`elastic`):** Applies $\pm$ strains to compute $C_{ij}$, Voigt–Reuss–Hill bulk/shear/Young's moduli ($B, G, E$), Poisson ratio $\nu$, Pugh ratio ($B/G$), Chen Vickers hardness ($H_v$), Born stability, and Debye temperature.
- **Phonons (`phonons`):** Computes phonon frequencies via finite displacements; flags imaginary modes (`dyn_stable`), Debye temperature, and vibrational free energy $F_{\text{vib}}$.
- **Thermal (`thermal`):** Estimates volumetric thermal expansion $\alpha_V$, heat capacity $C_p$, and Slack lattice thermal conductivity $\kappa_L$.
- **Battery (`battery`):** Detects mobile ions (`Li`, `Na`, `K`, `Mg`, `Zn`) and estimates average intercalation voltage (V), theoretical capacity (mAh/g), volume change (%), and NEB ion-hop migration barrier (eV).
- **Catalysis (`catalysis`):** Generates low-index surface slabs and estimates surface energy ($\text{J/m}^2$), HER $\Delta G_{\text{H}^*}$ (eV), and OER overpotential $\eta$ (V).
- **Defects (`defects`):** Computes neutral vacancy formation energies (including oxygen vacancy $E_{\text{vac,O}}$ and oxide reducibility index).

---

## 6. Results, 3D Viewer & Charts

### Ranked Table & Detail Drawer
- **Electronic classes:**
  - **Metal:** $P(\text{metal}) \ge 0.5$ or gap $< 0.1\text{ eV}$
  - **Semiconductor:** $0.1\text{ eV} \le \text{gap} \le 4.0\text{ eV}$
  - **Insulator:** $\text{gap} > 4.0\text{ eV}$
  - Predictions with $P(\text{metal})$ between `0.35` and `0.65` are marked **uncertain (`?`)**.
- **Score explanation:** Click any row to see the exact breakdown of why it received its `0–100` application score, stability weighting, and element penalties. Unknown or plugin-specific keys appear under **Extra properties**.
- **Multi-objective ranking:** Combine multiple properties with custom weights, compute Pareto ranks, or write safe score formulas.
- **Projects:** Organize runs into project folders, star favorites, add notes, and compare 2–4 materials side by side.

### 3D Crystal Viewer
- Inspect structures offline in WebGL: toggle between **input** and **relaxed** structures, display coordination polyhedra, bonds, unit cell edges, supercells, and download the relaxed `.cif` file.

### Interactive Charts
- **Pareto front:** Plot any 2–3 competing objectives (e.g., $E_{\text{hull}}$ vs. band gap or voltage).
- **Element-pair heatmaps:** Visualize trends across combinatorial `{A}{B}O3` generator runs.
- **E–V curves, phonon bands/DOS, gap histograms, and ML-vs-DFT parity plots.**

### Output Files
Every run saves a crash-safe folder containing:
- `results.csv` — flat table ready for Excel or Origin
- `results.json` — full nested results, per-model data, and score reasons
- `report.html` — shareable summary report
- `structures/*.cif` — ML-relaxed crystal structures (open in VESTA)
- `vasp_candidates/` — top-$N$ `POSCAR` files ready for DFT
- `run_card.json` — reproducibility metadata (versions, model keys, config hash, seeds)

---

## 7. VASP Bridge (DFT Handoff & Import)

1. **VASP Bridge Out:** Select your top candidates and export complete DFT input folders:
   - `POSCAR` (from the ML-relaxed structure)
   - `INCAR` (Materials Project-compatible defaults with `ISPIN`, `MAGMOM`, and `LDAUTYPE=2` Hubbard $U$ for $3d$ transition-metal oxides/fluorides)
   - `KPOINTS` (automatic mesh by reciprocal density)
   - `POTCAR` recommendation list (e.g., `Li_sv`, `O`, `Ti_sv`)
   - Optional **Quantum ESPRESSO** (`pw.in`) input generation is also supported.
2. **VASP Bridge In:** Once your VASP jobs finish, point MatScreen Studio to the folder containing `vasprun.xml` or `OUTCAR` files. The app imports DFT energies, forces, stresses, and band gaps side by side with ML predictions, generates **ML-vs-DFT parity plots**, and exports `.extxyz` datasets for fine-tuning.

---

## 8. Fine-Tuning MACE on Your DFT Data

If your target chemistry (for example, rare-earth cuprates or doped oxides) shows systematic errors against your VASP results, you can fine-tune a MACE foundation model:

1. Export your converged VASP trajectories/frames to `.extxyz` via **VASP Bridge In**.
2. Open the fine-tuning workflow and select a base model (e.g., `mace-mp-0-small` or `mace-mp-0-medium`).
3. MatScreen Studio splits your DFT data into training/validation sets and **mixes in a replay set** from the foundation distribution so the model does not "forget" general chemistry.
4. After training (`mace.cli.run_train`), the new model is registered locally in `~/.matscreen/finetuned_models.json` and automatically benchmarked against the base model on held-out DFT forces and energies.

---

## 9. Active Learning (Closed-Loop DFT Selection)

Instead of picking DFT candidates by hand or at random, use **Active Learning** to choose the next $k$ structures to calculate with VASP:

- Combines **predicted promise** (your target property or application score) with **model uncertainty** (e.g., ensemble spread or tree standard deviation) and **applicability-domain confidence**.
- Supports **Expected Improvement (EI)** and **Upper Confidence Bound (UCB)** acquisition functions.
- Excludes structures already in your DFT dataset, outputs ranked `acq_score` values with human-readable reasons, and feeds directly into **VASP Bridge Out → VASP → VASP Bridge In → Fine-Tuning** to iteratively improve accuracy in fewer DFT runs.

---

## 10. Troubleshooting & Tips

- **Keyboard shortcuts:** `Ctrl + Enter` starts screening; `Esc` closes the detail drawer.
- **Engine Doctor:** If a model fails to load, open **Settings → Doctor** to check Python environment paths (`default` Python 3.14 engine and optional `py312` engine for external zoo models).
- **Resuming interrupted runs:** Runs cache finished items by structure hash, model, and parameters — restarting the same job skips already-completed structures.
