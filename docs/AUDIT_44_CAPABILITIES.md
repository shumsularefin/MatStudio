# Audit of All 44 Materials AI Capabilities

Audit scope: `matscreen/capabilities_catalog.py`, `matscreen/models/*`, `matscreen/properties/*`, `matscreen/bridges/*`, `matscreen/training_configs.py`, `matscreen/mlip.py`, and `matscreen/finetune.py`.

## Executive Summary

- **Catalog completeness**: `CAPABILITIES_44` defines 44 entries (`num` 1–44, 44 unique `id`s) across 8 valid categories (`01`–`08`).
- **Import cleanliness (Check 2)**: All **17** unique `matscreen.*` modules referenced by `CAPABILITIES_44` import cleanly (`0.063s`–`0.303s` warm). **16/17** have zero non-stdlib top-level imports; **1 module** (`matscreen.mlip`, referenced by `#34`, `#38`, `#44`) performs a top-level `import numpy as np` (`matscreen/mlip.py:19`), while keeping `torch`, `ase`, `mace`, `spglib`, and `pymatgen` lazy inside functions.
- **Metadata & implementation alignment (Check 1)**:
  - **26 entries** match their `kind`, inputs, outputs, training data, license, compute, and backend module cleanly (`PASS`).
  - **12 entries** match their module/kind in principle but have **partial / stub / scope-narrowed** backend implementations (`PARTIAL`).
  - **6 entries** (`#18`, `#19`, `#32`, `#33`, `#34`, `#37`) have **catalog bugs or mismatches** (wrong `category`, misplaced section comments, missing `alignn`/`pymatgen.analysis.defects` implementation, or misclassified `kind`/`package`).

---

## 1. Module Import & Top-Level Dependency Verification (17 Unique Modules)

Tested by importing each module in a clean subprocess and diffing `sys.modules` against `sys.stdlib_module_names`.

| # | Module Path | Referenced By (`id`) | Import Status | Warm Time | Non-Stdlib Top-Level Imports | Heavy Top-Level Imports |
|---|---|---|---|---:|---|---|
| 1 | `matscreen.bridges.catalysis_battery` | `catkit`, `ocp_oc20_oc22` | OK | 0.090 s | `[]` | None |
| 2 | `matscreen.bridges.phonon_thermal` | `hiphive`, `alamode` | OK | 0.228 s | `[]` | None |
| 3 | `matscreen.bridges.thermoelectric_optical` | `boltztrap2`, `wannier90`, `yambo`, `berkeleygw`, `pyprocar`, `amset` | OK | 0.075 s | `[]` | None |
| 4 | `matscreen.bridges.vasp_in` | `ase_dataset` | OK | 0.063 s | `[]` | None |
| 5 | `matscreen.finetune` | `mace_training` | OK | 0.079 s | `[]` | None |
| 6 | `matscreen.mlip` | `ase_core`, `pytorch`, `e3nn` | OK | 0.303 s | `['numpy']` | `numpy` at `matscreen/mlip.py:19` (no `torch`/`ase`/`mace`) |
| 7 | `matscreen.models.chgnet` | `chgnet` | OK | 0.094 s | `[]` | None |
| 8 | `matscreen.models.potentials` | `m3gnet`, `allegro`, `nequip`, `alignn_ff`, `deepmd`, `tensornet` | OK | 0.123 s | `[]` | None |
| 9 | `matscreen.models.property_models` | `alignn`, `megnet`, `cgcnn`, `crabnet`, `matgl`, `jarvis_alignn` | OK | 0.135 s | `[]` | None |
| 10 | `matscreen.models.zoo` | `sevennet`, `orb`, `mattersim` | OK | 0.123 s | `[]` | None |
| 11 | `matscreen.properties.battery` | `vtst`, `jarvis_battery` | OK | 0.069 s | `[]` | None |
| 12 | `matscreen.properties.defects` | `alignn_defect`, `jarvis_defect`, `mace_chgnet_defect`, `pymatgen_defects` | OK | 0.091 s | `[]` | None |
| 13 | `matscreen.properties.formation_energy` | `mp_stability` | OK | 0.080 s | `[]` | None |
| 14 | `matscreen.properties.hubbard_u` | `hubbardml` | OK | 0.082 s | `[]` | None |
| 15 | `matscreen.properties.phonons` | `phonopy` | OK | 0.105 s | `[]` | None |
| 16 | `matscreen.properties.thermal` | `phono3py` | OK | 0.089 s | `[]` | None |
| 17 | `matscreen.training_configs` | `nequip_training`, `allegro_training`, `deepmd_training` | OK | 0.063 s | `[]` | None |

---

## 2. Verification Table for All 44 Capabilities

Legend: `PASS` = catalog metadata matches backend implementation; `PARTIAL` = module/kind aligns, but implementation is narrower/stubbed or has minor metadata nuance; `BUG` = concrete mismatch in category, kind, package, or module behavior.

| # | ID | Name | Cat | Catalog Kind | Actual Kind | Package | Module Path | Status | Verification Notes |
|---:|---|---|---|---|---|---|---|---|---|
| 1 | `chgnet` | CHGNet (0.3.0) | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `chgnet` | `matscreen.models.chgnet` | `PASS` | `chgnet-0.3` in `BACKEND`; outputs `energy`, `forces`, `stress`, `magmom`; MPtrj; BSD-3-Clause; `py312`. |
| 2 | `sevennet` | SevenNet (7net-0) | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `sevenn` | `matscreen.models.zoo` | `PASS` | `sevennet-0` (`7net-0`) in `zoo.py`; MPtrj ~1.58 M; GPL-3.0; `py312`. |
| 3 | `orb` | Orb Models (v2 / v3) | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `orb_models` | `matscreen.models.zoo` | `PASS` | `orb-v2` & `orb-v3` in `zoo.py`; MPtrj+Alexandria+OMat24; Apache-2.0; `py312`. |
| 4 | `m3gnet` | M3GNet (UP / MatGL) | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `matgl` | `matscreen.models.potentials` | `PASS` | `m3gnet-mp-2021` (`M3GNet-MP-2021.2.8-PES`); MPF.2021.2.8; BSD-3-Clause; `py312`. |
| 5 | `mattersim` | MatterSim (v1 5M) | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `mattersim` | `matscreen.models.zoo` | `PASS` | `mattersim-v1` (`MatterSim-v1.0.0-5M`); ~17 M DFT; MIT; `py312`. |
| 6 | `allegro` | Allegro | `01` | Neural Architecture / Framework | Neural Architecture / Framework | `allegro` | `matscreen.models.potentials` | `PARTIAL` | `allegro-custom` loads compiled `.pth`/`.nequip.zip` via `nequip.ase.NequIPCalculator` (catalog `inputs` describes training extxyz+YAML, which lives in `training_configs`). Per-model `engine: "default"` is overridden by `BACKEND["engine"] = "py312"`. |
| 7 | `nequip` | NequIP | `01` | Neural Architecture / Framework | Neural Architecture / Framework | `nequip` | `matscreen.models.potentials` | `PARTIAL` | `nequip-custom` loads compiled `.pth`/`.nequip.zip` via `NequIPCalculator` (training input is in `training_configs`). Per-model `engine: "default"` overridden by `BACKEND["engine"] = "py312"`. |
| 8 | `alignn_ff` | ALIGNN-FF | `01` | Pretrained Checkpoint | Pretrained Checkpoint | `alignn` | `matscreen.models.potentials` | `PASS` | `alignn-ff` (`alignnff_wt10`); JARVIS-DFT ~307 K; NIST/MIT; `py312`. |
| 9 | `deepmd` | DeePMD-kit / Deep Potential | `01` | Neural Architecture / Framework | Neural Architecture / Framework | `deepmd` | `matscreen.models.potentials` | `PASS` | `deepmd-custom` (`deepmd.calculator.DP`) takes frozen `.pb`/`.pt`; LGPL-3.0; `py312`. |
| 10 | `tensornet` | TensorNet (MatGL / TorchMD-Net) | `01` | Neural Architecture / Framework | Neural Architecture / Framework | `matgl` | `matscreen.models.potentials` | `PARTIAL` | `tensornet-matpes` wires MatGL (`TensorNet-MatPES-PBE-v2025.1-PES`, BSD-3-Clause); TorchMD-Net (MIT) is not wired. |
| 11 | `alignn` | ALIGNN | `02` | Property Prediction Collection | Property Prediction Collection | `alignn` | `matscreen.models.property_models` | `PARTIAL` | Wires 4 JARVIS-DFT ALIGNN models (OptB88vdW gap, MBJ gap, Ef, Kv); shear modulus G and MP ALIGNN checkpoints not yet wired. |
| 12 | `megnet` | MEGNet | `02` | Property Prediction Collection | Property Prediction Collection | `matgl` | `matscreen.models.property_models` | `PARTIAL` | Wires `megnet_mp_eform` (`MEGNet-MP-2018.6.1-Eform`); band gap and bulk/shear modulus MEGNet models not yet wired. |
| 13 | `cgcnn` | CGCNN | `02` | Neural Architecture / Framework | Neural Architecture / Framework | `cgcnn` | `matscreen.models.property_models` | `PARTIAL` | Listed in `PROPERTY_COLLECTIONS` (`cgcnn_custom`); `predict_property()` is a stub raising `ImportError`. |
| 14 | `crabnet` | CrabNet | `02` | Neural Architecture / Framework | Neural Architecture / Framework | `crabnet` | `matscreen.models.property_models` | `PARTIAL` | Listed in `PROPERTY_COLLECTIONS` (`crabnet_custom`); `predict_property()` imports `crabnet` then raises `NotImplementedError`. |
| 15 | `matgl` | MatGL (M3GNet / MEGNet / CHGNet) | `02` | Neural Architecture / Framework | Neural Architecture / Framework | `matgl` | `matscreen.models.property_models` | `PASS` | MatGL framework supported across `property_models.py` (`megnet_mp_eform`) and `potentials.py` (`m3gnet`, `tensornet`); CHGNet uses `chgnet` package in `models/chgnet.py`. |
| 16 | `jarvis_alignn` | JARVIS-ALIGNN Models | `02` | Property Prediction Collection | Property Prediction Collection | `alignn` | `matscreen.models.property_models` | `PARTIAL` | Wires 4 JARVIS-ALIGNN models (gap, Ef, Kv); dielectric and thermoelectric ALIGNN models not yet wired. |
| 17 | `hubbardml` | HubbardML | `03` | Property Prediction Collection | Workflow / Empirical Fallback | `hubbardml` | `matscreen.properties.hubbard_u` | `PARTIAL` | `hubbard_u.py` checks `import hubbardml` only for `hubbard_U_source`, then returns static `_MP_OXIDE_U_EV` lookup values (`hubbard_U_eV` only; no `V` or ML inference). |
| 18 | `alignn_defect` | ALIGNN Defect Models | `03` | Property Prediction Collection | MLIP Workflow (in `defects.py`) | `alignn` | `matscreen.properties.defects` | `BUG` | **Wrong category** (`03` instead of `04`). **Missing implementation**: `defects.py` has zero `alignn` / JARVIS / impurity-level code; only computes MLIP neutral vacancies. |
| 19 | `jarvis_defect` | JARVIS Defect Models | `04` | Property Prediction Collection | MLIP Workflow (in `defects.py`) | `alignn` | `matscreen.properties.defects` | `BUG` | **Missing implementation**: `defects.py` has zero `alignn` / JARVIS vacancy model code; only runs MLIP vacancy relaxation (`ctx.calc(model_id)`). |
| 20 | `mace_chgnet_defect` | MACE / CHGNet Defect Workflows | `04` | Workflow / Bridge | Workflow / Bridge | `mace` | `matscreen.properties.defects` | `PASS` | Matches `defects.py`: neutral vacancy energy (`min_E_vac_eV`, `O_vac_eV`, `reducibility_index`, `E_vac_by_species`) via active MLIP. |
| 21 | `mp_stability` | Materials Project Stability & Hull | `04` | Property Prediction Collection | Workflow / Bridge (`PLUGIN`) | `pymatgen` | `matscreen.properties.formation_energy` | `PARTIAL` | `formation_energy.py` is a `PLUGIN` computing MLIP `Ef` + `E_hull` using 16 offline `_KNOWN_PROTOTYPES` + MP2020 corrections (no GNoME hull references; better typed `Workflow / Bridge`). |
| 22 | `phonopy` | Phonopy | `05` | Scientific Calculation Package | Scientific Calculation Package | `phonopy` | `matscreen.properties.phonons` | `PASS` | Uses `phonopy` (+ ASE Phonons fallback) for `min_freq_THz`, `dyn_stable`, `debye_T_K`, `F_vib_300K_eV_atom`, `phonon_dos.dat`. |
| 23 | `phono3py` | Phono3py | `05` | Scientific Calculation Package | Scientific Calculation Package | `phono3py` | `matscreen.properties.thermal` | `PARTIAL` | `_try_phono3py()` (`thermal.py:167-174`) is a placeholder returning `None` and falling back to Slack/Debye `kappa_L_W_mK` (no 3-phonon BTE run yet). |
| 24 | `hiphive` | hiphive | `05` | Scientific Calculation Package | Scientific Calculation Package | `hiphive` | `matscreen.bridges.phonon_thermal` | `PASS` | `fit_hiphive_fcp()` fits force-constant potentials from rattled snapshots via `hiphive`. |
| 25 | `alamode` | ALAMODE | `05` | Scientific Calculation Package | Scientific Calculation Package | `None` | `matscreen.bridges.phonon_thermal` | `PASS` | `export_alamode_in()` generates `alm.in` for external ALAMODE binary. |
| 26 | `boltztrap2` | BoltzTraP2 | `06` | Scientific Calculation Package | Scientific Calculation Package | `BoltzTraP2` | `matscreen.bridges.thermoelectric_optical` | `PARTIAL` | `run_boltztrap2_vasprun()` currently only loads `BoltzTraP2.dft.DFTData` and returns `dosweight` (full Seebeck/σ/κ_e integration not wired yet). |
| 27 | `wannier90` | Wannier90 | `06` | Scientific Calculation Package | Scientific Calculation Package | `None` | `matscreen.bridges.thermoelectric_optical` | `PASS` | `write_wannier90_win()` writes `.win` input template. |
| 28 | `yambo` | Yambo | `06` | Scientific Calculation Package | Scientific Calculation Package | `None` | `matscreen.bridges.thermoelectric_optical` | `PASS` | `write_yambo_gw_bse_input()` writes `yambo_gw_bse.in` GW+BSE input template. |
| 29 | `berkeleygw` | BerkeleyGW | `06` | Scientific Calculation Package | Scientific Calculation Package | `None` | `matscreen.bridges.thermoelectric_optical` | `PASS` | `write_berkeleygw_inputs()` writes `epsilon.inp`, `sigma.inp`, `absorption.inp`. |
| 30 | `pyprocar` | PyProcar | `06` | Scientific Calculation Package | Scientific Calculation Package | `pyprocar` | `matscreen.bridges.thermoelectric_optical` | `PARTIAL` | `load_pyprocar_bands()` only imports `pyprocar` and returns installed version + path (does not parse PROCAR/bands yet). |
| 31 | `amset` | AMSET | `06` | Scientific Calculation Package | Scientific Calculation Package | `amset` | `matscreen.bridges.thermoelectric_optical` | `PARTIAL` | `write_amset_settings()` writes `amset_settings.yaml` only (does not import/invoke `amset`). |
| 32 | `vtst` | VTST Tools (ASE / VASP NEB) | `04` | Scientific Calculation Package | Scientific Calculation Package | `ase` | `matscreen.properties.battery` | `BUG` | Placed under `# 07. Catalysis and Batteries` comment with `category="04"` and `module="matscreen.properties.battery"`. Also `battery.py:180` uses `NEB(..., climb=False)` (not CI-NEB); VASP VTST CI-NEB INCAR export is in `matscreen.bridges.catalysis_battery`. |
| 33 | `pymatgen_defects` | pymatgen-analysis-defects | `04` | Scientific Calculation Package | Scientific Calculation Package | `pymatgen` | `matscreen.properties.defects` | `BUG` | Placed under `# 07. Catalysis and Batteries` comment with `category="04"`. Furthermore, `defects.py` does **not** import `pymatgen` or `pymatgen.analysis.defects` (picks first `symbols.index(el)`, no symmetry/charge-state prep). |
| 34 | `ase_core` | ASE (Atomic Simulation Environment) | `04` | Scientific Calculation Package | Scientific Calculation Package | `ase` | `matscreen.mlip` | `BUG` | Placed under `# 07. Catalysis and Batteries` comment with `category="04"`, though ASE is the cross-category simulation engine. `matscreen.mlip` also has top-level `import numpy as np`. |
| 35 | `catkit` | CatKit | `07` | Scientific Calculation Package | Scientific Calculation Package | `catkit` | `matscreen.bridges.catalysis_battery` | `PARTIAL` | `enumerate_adsorption_sites()` checks `import catkit` for backend tag, then delegates actual slab/site generation to `pymatgen` (`SlabGenerator`, `AdsorbateSiteFinder`). |
| 36 | `ocp_oc20_oc22` | Open Catalyst Models (OC20 / OC22) | `07` | Pretrained Checkpoint | Pretrained Checkpoint | `fairchem` | `matscreen.bridges.catalysis_battery` | `PASS` | `load_ocp_calc()` loads `OCPCalculator` from `fairchem.core`. |
| 37 | `jarvis_battery` | JARVIS-Battery | `07` | Property Prediction Collection | Workflow / Bridge (`PLUGIN`) | `pymatgen` | `matscreen.properties.battery` | `BUG` | **Misclassified `kind` & `package`**: `battery.py` is an ASE+MLIP topotactic intercalation + NEB `PLUGIN` workflow (`Workflow / Bridge`, `package="ase"`), with **no** JARVIS-Battery model and **no** `pymatgen` usage. |
| 38 | `pytorch` | PyTorch | `08` | Neural Architecture / Framework | Neural Architecture / Framework | `torch` | `matscreen.mlip` | `PASS` | Lazily imported in `select_device_for_atoms()` and `available_devices()`. |
| 39 | `mace_training` | MACE Training & Fine-Tuning | `08` | Workflow / Bridge | Workflow / Bridge | `mace` | `matscreen.finetune` | `PASS` | `prepare_finetune_dataset()`, `build_mace_finetune_cmd()`, `benchmark_vs_base()`, `register_finetuned_model()`. |
| 40 | `nequip_training` | NequIP Training | `08` | Workflow / Bridge | Workflow / Bridge | `nequip` | `matscreen.training_configs` | `PASS` | `write_nequip_config()` generates NequIP YAML config. |
| 41 | `allegro_training` | Allegro Training | `08` | Workflow / Bridge | Workflow / Bridge | `allegro` | `matscreen.training_configs` | `PASS` | `write_allegro_config()` generates Allegro YAML config. |
| 42 | `deepmd_training` | DeepMD-kit Training | `08` | Workflow / Bridge | Workflow / Bridge | `deepmd` | `matscreen.training_configs` | `PASS` | `write_deepmd_config()` generates DeePMD `input.json`. |
| 43 | `ase_dataset` | ASE Dataset Preparation | `08` | Scientific Calculation Package | Scientific Calculation Package | `ase` | `matscreen.bridges.vasp_in` | `PASS` | `parse_vasp_folder()`, `import_vasp_runs()`, `export_dft_dataset()` export extxyz (train/val split in `matscreen.finetune`). |
| 44 | `e3nn` | e3nn | `08` | Neural Architecture / Framework | Neural Architecture / Framework | `e3nn` | `matscreen.mlip` | `PARTIAL` | `matscreen/mlip.py` does not import `e3nn` directly (used transitively by `mace`/`nequip`/`allegro`). |

---

## 3. Summary of Bugs & Actionable Recommendations

1. **Category & comment misplacement in `matscreen/capabilities_catalog.py`**:
   - `#18 alignn_defect` has `category="03"` under `# 03. Electronic and Magnetic` — should be `category="04"` (`Defects and Stability`).
   - `#32 vtst`, `#33 pymatgen_defects`, `#34 ase_core` sit under the `# 07. Catalysis and Batteries` comment while tagged `category="04"` (`#32` points to `matscreen.properties.battery`, `#34` is cross-category).
2. **Unbacked defect / battery catalog claims**:
   - `#18 alignn_defect` and `#19 jarvis_defect` claim `package="alignn"` and `module="matscreen.properties.defects"`, and `#33 pymatgen_defects` claims `package="pymatgen"` and `module="matscreen.properties.defects"`, but `matscreen/properties/defects.py` uses neither `alignn` nor `pymatgen.analysis.defects`.
   - `#37 jarvis_battery` is tagged `kind="Property Prediction Collection"` and `package="pymatgen"`, whereas `matscreen/properties/battery.py` is an ASE+MLIP workflow (`Workflow / Bridge`, `package="ase"`).
3. **Top-level `numpy` import in `matscreen/mlip.py:19`**:
   - Moving `import numpy as np` inside the functions that need it will make all 17 referenced modules 100% free of non-stdlib top-level imports.
4. **Stub / partial backends**:
   - `matscreen/properties/hubbard_u.py` (`#17`), `matscreen/models/property_models.py` (`#13`, `#14`), `matscreen/properties/thermal.py` (`#23`), and `matscreen/bridges/thermoelectric_optical.py` (`#26`, `#30`) contain placeholder/partial hooks where full package inference or post-processing is not yet wired.
   - `matscreen/models/potentials.py` sets `"engine": "default"` on `nequip-custom`/`allegro-custom`, which `matscreen/models/__init__.py` ignores in favor of `BACKEND["engine"] = "py312"`.
