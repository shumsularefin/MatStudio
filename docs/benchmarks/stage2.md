# Stage 2 Gate 2 Benchmark & Scientific Review

**Model evaluated**: `mace-mp-0-small` (CPU, `float32`)  
**Scope**: Stage 2 property plugins (`phonons`, `elastic`, `catalysis`, `battery`, `defects`, `thermal`) and `applications.py` scoring integration across `Si_diamond.cif`, `Cu_fcc.cif`, `SrTiO3_cubic.cif`, and synthetic $R\bar{3}m$ $\text{LiCoO}_2$.  
**Total runtime**: 22.87 s (`phonons` used the `ase.phonons.Phonons` fallback because `phonopy` is not installed in `mlip-env`; `elastic` used `relax_ions=0`).

---

## 1. Gate 2 Benchmark Results vs Reference Values

| Material | Plugin | Property | MLIP (`mace-mp-0-small`, `float32`) | Literature / MP Reference | Agreement & Notes |
|---|---|---|---:|---:|---|
| `Si_diamond.cif` | `elastic` | `C11_GPa` | 127.49 GPa | ~166 GPa (expt), ~151 GPa (PBE) | ~16% softer than PBE (`mace-mp-0-small` + `float32` + `relax_ions=0`) |
| `Si_diamond.cif` | `elastic` | `B_VRH_GPa` | 70.86 GPa | ~98 GPa (expt), ~89 GPa (PBE) | Softer bulk modulus; `born_stable = True` |
| `Si_diamond.cif` | `phonons` | `dyn_stable` | `False` (`-0.1593 THz`) | `True` ($\ge 0$ THz) | Barely below `-0.15 THz` cutoff due to `float32` + ASE fallback noise |
| `Si_diamond.cif` | `thermal` | `Cp_J_mol_K` | 21.983 J/(mol·K) | 19.79 J/(mol·K) (expt 298 K) | Within ~11% of experiment |
| `Si_diamond.cif` | `thermal` | `kappa_L_W_mK` | 13.189 W/(m·K) | ~148 W/(m·K) (expt 300 K) | Slack model + Dugdale-MacDonald $\gamma$ underpredicts Si |
| `Cu_fcc.cif` | `catalysis` | `surface_energy_J_m2` | 1.3101 J/m² | ~1.30–1.34 J/m² (PBE), ~1.8 J/m² (expt) | Matches DFT-PBE on `(111)` facet |
| `Cu_fcc.cif` | `catalysis` | `dG_H_eV` | -0.1108 eV | ~+0.10 to +0.20 eV (PBE) | Overbinds H* by ~0.2 eV (atop site only) |
| `SrTiO3_cubic.cif` | `defects` | `O_vac_eV` | 5.019 eV | ~5.3–5.8 eV (PBE, O-rich) | Good agreement; `Sr: 8.04`, `Ti: 14.12 eV` |
| Synthetic $R\bar{3}m$ $\text{LiCoO}_2$ | `battery` | `avg_voltage_V` | 3.327 V | ~3.9–4.1 V (expt/PBE+U), ~3.3–3.5 V (GGA) | Expected GGA-level voltage underestimation |
| Synthetic $R\bar{3}m$ $\text{LiCoO}_2$ | `battery` | `capacity_mAh_g` | 273.84 mAh/g | 273.84 mAh/g (theoretical $x=1$) | Exact stoichiometric Faraday capacity |

*(Per-material benchmark runtimes: `Si_diamond` 3.32 s, `Cu_fcc` 5.35 s, `SrTiO3_cubic` 2.40 s, `LiCoO2_R3m` 11.80 s.)*

---

## 2. Scientific Review by Plugin & `applications.py`

### `phonons.py`
- **Units & physics**: `min_freq_THz` (THz), `debye_T_K` (K), `F_vib_300K_eV_atom` (eV/atom). Harmonic $F_{\text{vib}}(300\text{ K})$ and second-moment $\Theta_D = \frac{1}{k_B}\sqrt{\frac{5}{3}\langle(\hbar\omega)^2\rangle}$ are physically exact.
- **Threshold & warning**: `dyn_stable = min_freq > -0.15` THz; warning wording (`"dynamically unstable (min phonon frequency ... THz)"`) is clear.
- **Caveat**: When `phonopy` is absent, the `ase.phonons.Phonons` fallback with `float32` can produce ~`-0.16 THz` acoustic noise on diamond Si, triggering a false `dyn_stable = False`.

### `elastic.py`
- **Units & physics**: `C11_GPa`, `C12_GPa`, `C44_GPa`, `B_VRH_GPa`, `G_VRH_GPa`, `E_VRH_GPa`, `H_chen_GPa` in GPa; `debye_T_elastic_K` in K. Uses Voigt engineering shear strain ($\gamma = 2\varepsilon_{ij}$), central differences ($\pm\text{strain\_mag}$), matrix symmetrization, exact eigenvalue Born stability (`np.all(eigvalsh(C) > 0)`), and Chen's Vickers hardness model.
- **Warning & caveat**: Born instability warning is clear. `2D` structures (`vac is not None`) are cleanly skipped. `mace-mp-0-small` softens shear constants (e.g., Si $C_{44} = 29.31\text{ GPa}$ with `relax_ions=0`).

### `catalysis.py`
- **Units & physics**: `surface_energy_J_m2` in J/m², `dG_H_eV` in eV, `oer_overpotential_V` in V. Symmetric slab $\gamma = (E_{\text{slab}} - N E_{\text{bulk}})/(2A)$ and Nørskov OER scaling ($\Delta G_{\text{OOH*}} = \Delta G_{\text{OH*}} + 3.20\text{ eV}$, $\eta = \max \Delta G_i - 1.23\text{ V}$) have correct signs and units.
- **Warnings & caveats**: Both the approximate-MLIP/no-solvation warning and non-symmetric slab dipole warning are clear. Adsorbates (`H`, `OH`, `O`) are placed only atop the highest-$z$ atom rather than sampling hollow/bridge sites, and gas-phase `H2`/`H2O` references use the solid-trained MLIP.

### `battery.py`
- **Units & physics**: `avg_voltage_V` (V), `capacity_mAh_g` (mAh/g), `vol_change_pct` (%), `hop_barrier_eV` (eV). Topotactic voltage $V = -(E_{\text{inter}} - E_{\text{deinter}} - n_{\text{ion}} E_{\text{metal}}) / (n_{\text{ion}} z)$ has the correct sign; Faraday capacity is exact; `vol_change_pct` is defined upon **de-intercalation** ($100(V_{\text{deinter}} - V_{\text{inter}})/V_{\text{inter}}$).
- **Warning & caveat**: Topotactic/no-SEI warning is clear. Full delithiation of $\text{LiCoO}_2$ without dispersion corrections overestimates $c$-axis expansion (`+11.98%`).

### `defects.py`
- **Units & physics**: Neutral vacancy formation energy $E_{\text{vac}} = E_{\text{defect}} - E_{\text{pristine}} + \mu_{\text{el}}$ (eV, positive = endothermic) and `reducibility_index` $= \text{clip}(1 - E_{\text{vac}}(\text{O})/6, 0, 1)$ have correct signs and units.
- **Warning & caveat**: Neutral/compact-supercell warning is clear. Supercells are capped at 32 atoms (e.g., `2x2x1` = 20 atoms for $\text{SrTiO}_3$), chemical potentials are fixed to elemental standard states (O-rich limit), and charged states ($V_{\text{O}}^{2+}$) are not modeled.

### `thermal.py`
- **Units & physics**: `alpha_V_1e5_K` ($10^{-5}\text{ K}^{-1}$), `Cp_J_mol_K` (J/(mol·K) per atom-mol), `kappa_L_W_mK` (W/(m·K)). Thermodynamic identity $C_P = C_V(1 + \gamma \alpha_V T)$ and Debye heat capacity are exact.
- **Warning & caveat**: Slack/Debye warning (`"κ_L is a Slack/Debye estimate (not full BTE/phono3py)"`) is clear. When $\gamma$ is not supplied, Dugdale-MacDonald ($\gamma = 0.5 B_0' - 0.5$) overestimates $\gamma$ for tetrahedral semiconductors like Si, inflating $\alpha_V$ (`4.09e-5 /K`) and underpredicting $\kappa_L$ (`13.19 W/(m·K)`).

### `applications.py`
- **Scoring & signs**: All Stage 2 metrics map with physically consistent directions: `thermoelectric` rewards low `kappa_L_W_mK` (20→2 W/(m·K)); `electrocatalyst_oer` rewards low `oer_overpotential_V` (1.2→0.4 V); `electrocatalyst_her` rewards small `|dG_H_eV|` (1.0→0.15 eV); `battery_cathode` rewards `avg_voltage_V` in `[2.5, 4.8]` V, high `capacity_mAh_g`, and low `hop_barrier_eV`; `dyn_stable=False` ($\times 0.3$) and `born_stable=False` ($\times 0.4$) properly penalize unstable candidates.
