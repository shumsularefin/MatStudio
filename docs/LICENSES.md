# MatScreen Studio — Model, Dataset & Dependency License Audit

> [!WARNING]
> **Commercial-use notice:** Some foundation models and tiers in MatScreen Studio use **academic / non-commercial** or **copyleft (GPL-3.0)** licenses. Always check the table below before using MatScreen Studio outputs or weights in a commercial product or proprietary pipeline.

---

## 1. Machine-Learning Interatomic Potentials (MLIPs)

| Model Key | Label | Training Data | License | Commercial Use? | Notes |
|---|---|---|---|---|---|
| `mace-mp-0-small` | MACE-MP-0 small | MPtrj (1.6M PBE/PBE+U) | **MIT** | **Yes** | Default in **Small** tier. |
| `mace-mp-0-medium` | MACE-MP-0 medium | MPtrj (1.6M PBE/PBE+U) | **MIT** | **Yes** | Default in **Medium** & **Ensemble** tiers. |
| `mace-mp-0-large` | MACE-MP-0 large | MPtrj (1.6M PBE/PBE+U) | **MIT** | **Yes** | Optional download. |
| `mace-mpa-0-medium` | MACE-MPA-0 medium | MPtrj + sAlex (~12M) | **MIT** | **Yes** | Default in **Heavy** & **Ensemble** tiers. |
| `mace-omat-0-medium` | MACE-OMAT-0 medium | OMat24 (~100M off-eq.) | **ASL (Academic Software License)** | **NO (Academic / Non-Commercial)** | **Warning:** Included in the **Ensemble** tier. Do not use `mace-omat-0-medium` for commercial work without obtaining an appropriate license. |
| `chgnet-0.3` | CHGNet 0.3.0 | MPtrj (1.5M + magmoms) | **BSD-3-Clause** | **Yes** | Runs in `py312` engine if installed. |
| `sevennet-0` | SevenNet-0 | MPtrj (~1.58M) | **GPL-3.0** | **Copyleft (Review)** | GPL-3.0 requires derivative/combined distributed works to be licensed under GPL-3.0. |
| `mattersim-v1` | MatterSim-v1 (5M) | MatterSim (~17M DFT) | **MIT** | **Yes** | Runs in `py312` engine. |
| `orb-v2` | Orb-v2 | MPtrj + Alexandria (~32M) | **Apache-2.0** | **Yes** | Runs in `py312` engine. |
| `uma-s-1` | UMA-S-1 (`fairchem`) | OMat24 + OC20 + ODAC23 + OMC25 + SPICE (~500M) | **FAIR Chemistry License** | **NO (Academic / Non-Commercial)** | **Warning:** Restricted to academic/non-commercial research. |
| `pet-mad` | PET-MAD | MAD (~95K PBEsol) | **BSD-3-Clause** | **Yes** | Runs in `py312` engine. |

---

## 2. Datasets & Online Data Sources

| Dataset / Source | Used For | License | Attribution / Conditions |
|---|---|---|---|
| **Matbench `expt_gap`** (`matscreen/data/matbench_expt_gap.json.gz`) | Training the Lite Random-Forest band-gap model (4,604 experimental gaps) | **CC-BY 4.0** | Cite Zhuo et al. (2018) and Dunn et al. (2020). Commercial use permitted with attribution. |
| **MPtrj** | Pretraining MACE-MP-0, CHGNet, SevenNet-0 | **CC-BY 4.0** | Materials Project / Ceder Group attribution required. |
| **Alexandria (`sAlex`)** | Pretraining MACE-MPA-0, Orb-v2 | **CC-BY 4.0** | Attribution required. |
| **OMat24 Dataset** | Pretraining MACE-OMAT-0, UMA-S-1 | **CC-BY 4.0** | Note: While the OMat24 *dataset* is CC-BY 4.0, the released *MACE-OMAT-0* and *UMA-S-1* model weights carry academic/non-commercial terms. |
| **Materials Project API** | Online structure & reference phase retrieval | **CC-BY 4.0** | Requires user's personal API key; cite Materials Project when publishing. |
| **OPTIMADE Providers** (MP, OQMD, Alexandria, JARVIS, COD, NOMAD) | Online structure search & import | **CC-BY 4.0 / Provider-specific** | Check individual provider terms (e.g., COD is CC0/public domain; OQMD/JARVIS/NOMAD vary by dataset). |

---

## 3. Core Software Dependencies

| Package | Role | License | Commercial Use? |
|---|---|---|---|
| `ase` | Atomistic simulation environment, optimizers, NEB, EOS | **LGPL-2.1-or-later** | Yes (dynamic linking / unmodified library) |
| `pymatgen` | Crystal structures, slabs, MP2020 corrections, VASP I/O | **MIT** | Yes |
| `mace-torch` | MACE neural network interatomic potential runtime & fine-tuning | **MIT** | Yes |
| `torch` (PyTorch) | Deep learning backend | **BSD-3-Clause** | Yes |
| `scikit-learn`, `numpy`, `scipy`, `pandas`, `joblib` | Lite ML models, linear algebra, data handling | **BSD-3-Clause** | Yes |
| `spglib` | Space-group & symmetry detection | **BSD-3-Clause** | Yes |
| `phonopy` (optional) | Harmonic phonon calculations | **BSD-3-Clause** | Yes |
| `pywebview` | Desktop GUI window wrapper | **BSD-3-Clause** | Yes |
| `psutil` | CPU/RAM monitoring | **BSD-3-Clause** | Yes |
| `openpyxl` | Excel export support | **MIT** | Yes |

---

## 4. Practical Checklist for Commercial Users

1. **Use permissive models only:** Stick to `mace-mp-0-small`, `mace-mp-0-medium`, `mace-mp-0-large`, `mace-mpa-0-medium` (MIT), `mattersim-v1` (MIT), `orb-v2` (Apache-2.0), `chgnet-0.3` (BSD-3-Clause), or `pet-mad` (BSD-3-Clause).
2. **Avoid the default `Ensemble` tier as-is** in commercial pipelines because it includes `mace-omat-0-medium` (ASL academic). Instead, configure a custom ensemble using only MIT/Apache/BSD models.
3. **Avoid `uma-s-1`** (FAIR Chemistry License — non-commercial) and review **GPL-3.0** obligations before bundling `sevennet-0` in distributed commercial software.
4. **Keep attributions:** Retain citations for Matbench, Materials Project, Alexandria, and OQMD/JARVIS/NOMAD when publishing or redistributing derived data.
