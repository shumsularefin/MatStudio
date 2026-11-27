# MatScreen Studio — Scientific Methods & Citations

This document summarizes the physical models, machine-learning architectures, thermodynamic corrections, and empirical relations implemented in MatScreen Studio, along with their primary literature citations.

---

## 1. Machine-Learning Interatomic Potentials (MLIPs)

### MACE Foundation Models (`mace-mp-0`, `mace-mpa-0`, `mace-omat-0`)
- **Architecture:** Multi-Atomic Cluster Expansion (MACE), an $E(3)$-equivariant message-passing neural network using higher-body-order messages to predict total energy, atomic forces (via autodifferentiation), and virial stress tensors.
- **MACE-MP-0 (small / medium / large):** Trained on **MPtrj** (~1.58–1.6 M PBE/PBE+U relaxation frames from the Materials Project).
- **MACE-MPA-0 (medium):** Trained on **MPtrj + sAlex** (~12 M PBE/PBE+U structures from Materials Project and subsampled Alexandria) for improved coverage across diverse crystal chemistries.
- **MACE-OMAT-0 (medium):** Trained on **OMat24** (~100 M off-equilibrium and rattled inorganic structures), improving forces/stresses far from equilibrium (e.g., defects, MD, high-strain states).
- **Limitations:** Trained primarily on PBE/PBE+U DFT; inherits PBE systematic trends (e.g., ~1–3% lattice overestimation) and does not predict electronic band structures directly.

### Spin-Aware & External Zoo Models
- **CHGNet 0.3.0:** Crystal Hamiltonian Graph Neural Network trained on MPtrj (~1.5 M structures) with explicit site-projected magnetic moments (`magmom`), enabling spin-state screening for transition-metal and rare-earth compounds.
- **External Model Zoo (`py312` engine):**
  - **SevenNet-0:** Scalable equivariant potential trained on MPtrj.
  - **MatterSim-v1 (5M):** Deep learning potential trained on ~17 M DFT structures across wide $(T, P)$ conditions.
  - **Orb-v2:** Graph-based neural potential trained on MPtrj + Alexandria (~32 M structures).
  - **UMA-S-1 (`fairchem`):** Universal Model for Atoms trained on OMat24 + OC20 + ODAC23 + OMC25 + SPICE (~500 M structures).
  - **PET-MAD:** Point-Edge Transformer trained on the Massive Atomic Diversity (MAD, ~95 K PBEsol structures) dataset.

---

## 2. Composition Band-Gap Model ("Lite") & Applicability Domain

- **Dataset:** **Matbench `expt_gap`** — 4,604 experimentally measured band gaps curated by Dunn et al. from the dataset of Zhuo, Mansouri Tehrani & Brgoch.
- **Model:** Dual Random Forest (`scikit-learn`):
  1. **Classifier** ($E_g = 0$ metal vs. $E_g > 0$ non-metal; ~92–93% cross-validated accuracy).
  2. **Regressor** ($E_g$ in eV trained on non-metals; ~0.43 eV cross-validated MAE).
  3. **Uncertainty:** Standard deviation across the 300 decision trees; metal/non-metal probabilities in $[0.35, 0.65]$ are flagged as uncertain.
- **Applicability Domain / OOD (`confidence`):** Computes $k$-nearest-neighbor ($k$-NN) distance in the 102-dimensional composition feature space to the training set, combined with MLIP ensemble disagreement when multiple models are run, yielding a calibrated `0–1` confidence score.
- **Limitations:** Composition-only (cannot distinguish polymorphs) and less accurate for strongly correlated $d/f$-electron oxides (e.g., Mott insulators).

---

## 3. Thermodynamic Stability & MP2020 Corrections

- **Formation Energy ($E_f$) & Energy Above Hull ($E_{\text{hull}}$):** Computed from the MLIP-relaxed total energy relative to elemental reference states and competing binary/ternary/multinary phases in the chemical system via convex-hull construction.
- **MP2020 Anion & GGA/GGA+U Corrections:** Applies Materials Project 2020 compatibility corrections (`MaterialsProject2020Compatibility` in `pymatgen`) for anions (O, S, F, Cl, Br, I, N, etc.) and GGA/GGA+U energy mixing when comparing against MP-style reference energies.

---

## 4. Equation of State (Birch–Murnaghan)

For 3D bulk crystals, the energy–volume curve $E(V)$ is sampled across isotropic volumetric strains (default $\pm 6\%$ over 7 points, with optional ionic relaxation at each volume) and fitted to the **3rd-order Birch–Murnaghan equation of state**:

$$E(V) = E_0 + \frac{9 V_0 B_0}{16} \left\{ \left[\left(\frac{V_0}{V}\right)^{2/3} - 1\right]^3 B_0' + \left[\left(\frac{V_0}{V}\right)^{2/3} - 1\right]^2 \left[6 - 4\left(\frac{V_0}{V}\right)^{2/3}\right] \right\}$$

yielding equilibrium volume $V_0$, bulk modulus $B_0$ (GPa), and its pressure derivative $B_0'$.

---

## 5. Elastic Tensor, Voigt–Reuss–Hill Averaging & Chen Hardness

- **Elastic Stiffness Tensor ($C_{ij}$):** Computed by applying $\pm$ Voigt strain perturbations ($\varepsilon_k$, default magnitude $0.01$, with optional internal ionic relaxation) and extracting the resulting stress tensor $\sigma_i = \sum_j C_{ij} \varepsilon_j$ (in GPa, $1\text{ eV/\AA}^3 = 160.2176634\text{ GPa}$).
- **Voigt–Reuss–Hill (VRH) Polycrystalline Moduli:** Averages the Voigt upper bound ($B_V, G_V$ from $C_{ij}$) and Reuss lower bound ($B_R, G_R$ from compliance $S = C^{-1}$):
  $$B_{\text{VRH}} = \frac{B_V + B_R}{2}, \quad G_{\text{VRH}} = \frac{G_V + G_R}{2}, \quad E_{\text{VRH}} = \frac{9 B_{\text{VRH}} G_{\text{VRH}}}{3 B_{\text{VRH}} + G_{\text{VRH}}}, \quad \nu = \frac{3 B_{\text{VRH}} - 2 G_{\text{VRH}}}{2(3 B_{\text{VRH}} + G_{\text{VRH}})}$$
- **Pugh Ratio & Born Stability:** Reports $B_{\text{VRH}} / G_{\text{VRH}}$ (ductile/brittle indicator, threshold $\approx 1.75$) and checks positive-definiteness of the symmetric $6\times 6$ $C_{ij}$ matrix (Born mechanical stability criteria).
- **Chen Vickers Hardness ($H_v$):** Empirical correlation from Chen et al. (2011) using $k = G_{\text{VRH}} / B_{\text{VRH}}$:
  $$H_v = 2 \left(k^2 G_{\text{VRH}}\right)^{0.585} - 3 \quad (\text{GPa})$$
- **Elastic Debye Temperature ($\Theta_D$):** Anderson isotropic acoustic velocity formulation from $B_{\text{VRH}}, G_{\text{VRH}}$ and mass density $\rho$.

---

## 6. Surfaces & Electrocatalysis (Nørskov OER / HER Scaling)

- **Slab Generation:** Low-index, preferably symmetric slabs are generated with `pymatgen.core.surface.SlabGenerator` and expanded laterally to minimize adsorbate self-interaction. Surface energy is computed as $\gamma = (E_{\text{slab}} - N E_{\text{bulk}}) / (2 A)$.
- **HER ($\Delta G_{\text{H}^*}$):** Evaluated using the Computational Hydrogen Electrode (CHE) reference $\frac{1}{2}\text{H}_2(g)$ with standard zero-point energy and entropy corrections.
- **OER Overpotential ($\eta_{\text{OER}}$):** Computed via Nørskov's 4-proton-coupled electron transfer mechanism ($\text{H}_2\text{O} \to \text{OH}^* \to \text{O}^* \to \text{OOH}^* \to \text{O}_2$) referenced to $\text{H}_2$ and $\text{H}_2\text{O}$ gas-phase energies and the thermodynamic equilibrium potential $1.23\text{ V}$ vs. RHE:
  $$\eta_{\text{OER}} = \frac{\max(\Delta G_1, \Delta G_2, \Delta G_3, \Delta G_4)}{e} - 1.23\text{ V}$$
  where universal scaling relations ($\Delta G_{\text{OOH}^*} \approx \Delta G_{\text{OH}^*} + 3.2\text{ eV}$) govern the volcano limit.

---

## 7. Thermal Properties & Slack Lattice Thermal Conductivity ($\kappa_L$)

- **Thermodynamics ($\alpha_V, C_p$):** Volumetric thermal expansion $\alpha_V$ and constant-pressure heat capacity $C_p(T)$ are estimated from the Grüneisen parameter $\gamma$ (from $B_0'$ via Slater/Dugdale–MacDonald relations or EOS fit) and Debye/phonon vibrational models.
- **Slack Equation for $\kappa_L$:** Acoustic-phonon lattice thermal conductivity (W/(m·K)) at temperature $T$ is estimated via Slack (1973):
  $$\kappa_L = A(\gamma) \frac{\bar{M} \Theta_a^3 \delta}{\gamma^2 n^{2/3} T}$$
  where $\bar{M}$ is average atomic mass (amu), $\delta = V_{\text{atom}}^{1/3}$ is the characteristic atomic spacing, $n$ is the number of atoms in the primitive cell, $\Theta_a = \Theta_D / n^{1/3}$ is the acoustic Debye temperature, and $A(\gamma) = \frac{2.43 \times 10^{-6}}{1 - 0.514/\gamma + 0.228/\gamma^2}$.

---

## 8. Battery Intercalation & Ion-Hop NEB

- **Topotactic Voltage & Capacity:** De-intercalating $n$ mobile ions $M^{z+}$ ($M \in \{\text{Li}, \text{Na}, \text{K}, \text{Mg}, \text{Zn}\}$) from the host structure gives the average open-circuit voltage relative to bulk metal $M$:
  $$V_{\text{avg}} = -\frac{E_{\text{host}+nM} - E_{\text{host}} - n E_{M,\text{bulk}}}{n z e}$$
  alongside theoretical gravimetric capacity (mAh/g via Faraday's constant $F = 96485.33\text{ C/mol}$) and fractional volume change (%).
- **Ion Migration Barrier (NEB):** Constructs a vacancy-mediated hop between nearest-neighbor mobile-ion sites and optimizes a Nudged Elastic Band (ASE `NEB`, initialized with IDPP interpolation) to obtain the migration barrier $E_a$ (eV).

---

## 9. Additional Descriptors & Workflows

- **Band Edges:** Butler–Ginley empirical electronegativity method ($E_{\text{CB}} = -\chi + E_g/2$ vs. vacuum, with $\text{H}^+/\text{H}_2 = -4.44\text{ eV}$ and $\text{O}_2/\text{H}_2\text{O} = -5.67\text{ eV}$ at pH 0).
- **Photovoltaic Limit:** Shockley–Queisser detailed-balance efficiency limit under AM1.5 / 5778 K blackbody illumination.
- **Perovskite Formability:** Goldschmidt tolerance factor $t$, octahedral factor $\mu$, and Bartel tolerance factor $\tau$.
- **Phonons:** Finite-displacement harmonic force constants via `phonopy` and primitive band paths via `seekpath`.
- **Dimensionality:** Covalent-bond connectivity scoring following Larsen et al. (2019).
- **Active Learning:** Bayesian-style candidate selection via Expected Improvement (EI) and Upper Confidence Bound (UCB) acquisition functions.

---

## 10. Primary References

1. **MACE:** I. Batatia et al., *MACE: Higher Order Equivariant Message Passing Neural Networks for Fast and Accurate Force Fields*, NeurIPS (2022), arXiv:2206.07697.
2. **MACE-MP-0:** I. Batatia et al., *A foundation model for atomistic materials chemistry*, arXiv:2401.00096 (2023).
3. **OMat24 / MACE-OMAT-0:** L. Barroso-Luque et al., *Open Materials 2024 (OMat24) Inorganic Materials Dataset and Models*, arXiv:2410.12771 (2024).
4. **CHGNet:** B. Deng et al., *CHGNet as a pretrained universal neural network potential for charge-informed atomistic modelling*, Nat. Mach. Intell. 5, 1031–1041 (2023).
5. **SevenNet:** Y. Park et al., *Scalable Parallel Algorithm for Graph Neural Network Interatomic Potentials in Molecular Dynamics Simulations*, J. Chem. Theory Comput. 20, 4857 (2024).
6. **MatterSim:** H. Yang et al., *MatterSim: A Deep Learning Atomistic Model Across Elements, Temperatures and Pressures*, arXiv:2405.04967 (2024).
7. **Orb:** M. Neumann et al., *Orb: A Fast, Scalable Neural Network Potential*, arXiv:2410.22570 (2024).
8. **UMA (`fairchem`):** B. M. Wood et al., *UMA: A Family of Universal Models for Atoms*, arXiv:2506.23971 (2025).
9. **PET-MAD:** A. Mazitov et al., *PET-MAD, a universal interatomic potential for advanced materials modeling*, arXiv:2503.14118 (2025).
10. **Matbench:** A. Dunn et al., *Benchmarking materials property prediction methods: the Matbench test set and Automatminer reference algorithm*, npj Comput. Mater. 6, 138 (2020).
11. **Experimental Band Gaps:** Y. Zhuo, A. Mansouri Tehrani & J. Brgoch, *Predicting the Band Gaps of Inorganic Solids by Machine Learning*, J. Phys. Chem. Lett. 9, 1668–1673 (2018).
12. **MP2020 Corrections:** A. Wang et al., *A framework for quantifying uncertainty in DFT energy corrections*, Comput. Mater. Sci. 187, 110029 (2021).
13. **Birch–Murnaghan EOS:** F. Birch, *Finite Elastic Strain of Cubic Crystals*, Phys. Rev. 71, 809 (1947).
14. **Voigt–Reuss–Hill:** R. Hill, *The Elastic Behaviour of a Crystalline Aggregate*, Proc. Phys. Soc. A 65, 349 (1952).
15. **Chen Hardness:** X.-Q. Chen, H. Niu, D. Li & Y. Li, *Modeling hardness of polycrystalline materials and bulk metallic glasses*, Intermetallics 19, 1275–1281 (2011).
16. **Nørskov CHE / OER Scaling:** J. K. Nørskov et al., *Origin of the Overpotential for Oxygen Reduction at a Fuel-Cell Cathode*, J. Phys. Chem. B 108, 17886 (2004); I. C. Man et al., *Universality in Oxygen Evolution Electrocatalysis on Oxide Surfaces*, ChemCatChem 3, 1159 (2011).
17. **Slack Thermal Conductivity:** G. A. Slack, *Nonmetallic crystals with high thermal conductivity*, J. Phys. Chem. Solids 34, 321–335 (1973); C. Toher et al., Phys. Rev. B 90, 174107 (2014).
18. **NEB & IDPP:** G. Henkelman, B. P. Uberuaga & H. Jónsson, J. Chem. Phys. 113, 9901 (2000); S. Smidstrup et al., J. Chem. Phys. 140, 214106 (2014).
19. **Bartel Tolerance Factor:** C. J. Bartel et al., *New tolerance factor to predict the stability of perovskite oxides and halides*, Sci. Adv. 5, eaav0693 (2019).
20. **Butler–Ginley Band Edges:** M. A. Butler & D. S. Ginley, J. Electrochem. Soc. 125, 228 (1978).
21. **Shockley–Queisser Limit:** W. Shockley & H. J. Queisser, J. Appl. Phys. 32, 510 (1961).
22. **Dimensionality:** P. M. Larsen et al., Phys. Rev. Mater. 3, 034003 (2019).
23. **Phonopy & Pymatgen & ASE:** A. Togo et al., J. Phys. Soc. Jpn. 92, 012001 (2023); S. P. Ong et al., Comput. Mater. Sci. 68, 314 (2013); A. H. Larsen et al., J. Phys.: Condens. Matter 29, 273002 (2017).
