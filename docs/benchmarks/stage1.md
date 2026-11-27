# Stage 1 Gate 1 Benchmark & Scientific Review

**Model evaluated**: `mace-mp-0-small` (CPU, `float64`)  
**Scope**: All 7 structures in `examples/structures/` + 200 held-out compositions from `matbench_expt_gap.json.gz` (4,404 train / 200 test, seed=42).  
**Total runtime**: 45.8 s

---

## 1. Benchmark Results on `examples/structures/`

| Structure | Formula | $N_{\text{atoms}}$ | $E_f$ (eV/atom) | $E_{\text{hull}}$ (eV/atom) | Competing phases | `struct_gap` (eV) | `lite_gap` (eV) | Agree | Mag. state ($\mu_B$) | Confidence (OOD dist) | Time (s) |
|---|---|---:|---:|---:|---|---:|---:|:---:|---|---:|---:|
| `CaWO4_scheelite.cif` | $\text{Ca}_4\text{W}_4\text{O}_{16}$ | 24 | -1.5423 | 0.0000 | `CaWO4` | 3.288 | 3.136 | True | non-magnetic (0.0) | 0.7000 (3.20) | 12.0 |
| `Cu_fcc.cif` | $\text{Cu}$ | 1 | 0.0000 | 0.0000 | `Cu` | 0.000 | 0.000 | True | non-magnetic (0.0) | **0.0253** (10.28, OOD) | 0.4 |
| `MoS2-WS2_heterostructure.cif` | $\text{MoS}_2\text{WS}_2$ | 6 | -2.0348 | 0.0030 | `0.50 WS2 + 0.50 MoS2` | 0.000 | 0.000 | True | FM (4.0) | 0.6054 (3.80) | 4.6 |
| `MoS2_monolayer.cif` | $\text{MoS}_2$ | 3 | -2.0597 | 0.0020 | `MoS2` | 1.256 | 1.303 | True | FM (2.0) | 0.7596 (2.81) | 0.5 |
| `NdCuO3_Pnma_VASP-FM.vasp` | $\text{Nd}_4\text{Cu}_4\text{O}_{12}$ | 20 | -2.3811 | 0.0000 | `NdCuO3` | 0.000 | 0.000 | True | unknown (20.0) | 0.8919 (1.81) | 9.6 |
| `Si_diamond.cif` | $\text{Si}_2$ | 2 | 0.0000 | 0.0000 | `Si` | 1.004 | 1.231 | True | non-magnetic (0.0) | **0.2944** (5.93, OOD) | 0.7 |
| `SrTiO3_cubic.cif` | $\text{SrTiO}_3$ | 5 | -3.5580 | 0.0000 | `SrTiO3` | 3.686 | 3.567 | True | non-magnetic (0.0) | 0.9217 (1.53) | 2.6 |

All 7 structures are ordered (`is_disordered = False`, `n_orderings_tested = 0`).

---

## 2. Held-Out Band-Gap & Applicability-Domain Benchmark (`matbench_expt_gap`)

Evaluated on 200 randomly held-out compositions (`seed=42`) after training `HistGradientBoostingClassifier` + `HistGradientBoostingRegressor` (`loss="absolute_error"`) on the remaining 4,404 compositions:

| Metric | Value |
|---|---:|
| Metal / non-metal classification accuracy | **93.0%** |
| Overall MAE (all 200 samples) | **0.2306 eV** |
| Non-metal MAE (`gap > 0`) | **0.4320 eV** |
| Mean confidence (3-NN applicability domain) | **0.8448** |
| OOD flag rate (`confidence < 0.4`) | **1.0%** |
| Evaluation time | 9.16 s |

---

## 3. Scientific Review & Caveats by Plugin

### `formation_energy.py`
- **Units & signs**: `Ef_eV_atom` and `E_hull_eV_atom` are in `eV/atom`; exothermic compounds have negative $E_f$, elemental solids give `0.0`, and $E_{\text{hull}}$ is clamped to $\ge 0.0$. `MoS2-WS2_heterostructure` correctly yields $E_{\text{hull}} = 0.003\text{ eV/atom}$ above `0.50 WS2 + 0.50 MoS2`.
- **MP2020 & hull caveats**:
  1. `MaterialsProject2020Compatibility(check_potcar=False)` is applied with `run_type="GGA"` on top of MLIP total energies (which are trained on MPtrj PBE/PBE+U without MP2020 post-hoc corrections), so anion/GGA+U corrections are approximate.
  2. Competing phases are limited to 16 hardcoded `_KNOWN_PROTOTYPES` plus elemental references. Missing ternary/binary phases (e.g., $\text{NdCu}_2\text{O}_4$, $\text{Sr}_2\text{TiO}_4$) can underestimate $E_{\text{hull}}$ (e.g., `NdCuO3_Pnma` reports $E_{\text{hull}} = 0.0$).
- **Warning wording**: Clear (`"Ef and E_hull are MLIP-referenced (approximate, not DFT-accurate; competing phases use local cached prototypes)"`).

### `structure_gap.py`
- **Units & comparison**: `struct_gap_eV` is in `eV`; `gap_lite_agree` and the `> 0.8 eV` disagreement warning behave as specified.
- **Caveats**:
  1. `matbench_expt_gap.json.gz` is composition-only, so `_train_model()` synthesizes the 6 structural features via `_comp_structural_proxies()` and sets `sg_number = 0.0` for all 4,604 training rows. Consequently, `sg_number` has zero learned split weight, and polymorph sensitivity comes only from proxy volume/density/NN-distance features rather than true polymorph labels.
  2. Rare multi-anion/multi-TM formulas such as `MoS2WS2` can be misclassified as metallic (`0.0 eV`) even though `MoS2` (`1.256 eV`) and `WS2` are semiconductors.

### `magnetism.py` & `models/chgnet.py`
- **`chgnet.py`**: Import-safe when `chgnet` is not installed (`ImportError` raised only inside `load_calc`); `capabilities` declares `{"energy", "forces", "stress", "magmom"}`.
- **`magnetism.py`**: Units are `μB`; non-magnetic structures (`CaWO4`, `Cu`, `Si`, `SrTiO3`) correctly return `0.0 μB`, `[]`, `"non-magnetic"`. Warning wording for non-spin-polarized calculators (e.g., MACE) is clear.
- **Caveats (MACE fallback mode)**:
  1. `_estimate_site_moments()` uses free-ion high-spin Hund's-rule `min(d, 10-d) + min(f, 14-f)` without crystal-field splitting or spin-orbit coupling. As a result, diamagnetic $2H$-$\text{MoS}_2$ ($\text{Mo}^{4+}$, $d^2$) is assigned `2.0 μB` (`"FM"`) and $\text{MoS}_2\text{WS}_2$ is assigned `4.0 μB` (`"FM"`).
  2. `total_magmom_muB` in fallback mode is always the unsigned sum of positive site estimates, even if `atoms.get_initial_magnetic_moments()` specifies AFM ordering.

### `disorder.py`
- **Units & behavior**: `disorder_E_spread_eV_atom` is in `eV/atom` (non-negative). Correctly skips ordered structures (`is_disordered=False`, `n_orderings_tested=0`) and updates `ctx.atoms`/`ctx.relaxed` to the lowest-energy ordered supercell before relaxation.
- **Caveat**: Supercell ranking uses unrelaxed single-point MLIP energies prior to `relax`.

### `confidence.py`
- **Calibration**: 3-NN Euclidean distance in standardized 102-feature composition space (`d_scale` calibrated to 90th percentile LOO distance at `confidence = 0.4`), combined with multi-MLIP energy/force spread when available.
- **Caveat**: Pure elemental solids (`Cu`, `Si`) are flagged as OOD (`confidence = 0.025` and `0.294`) because `matbench_expt_gap` is dominated by multi-element compounds (zero composition-spread features lie far from compound training points).
