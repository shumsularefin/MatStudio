"""Pure-Python catalogue of models, tiers, structure families and constants (no numpy needed)."""

H2_LEVEL = -4.44   # H+/H2 vs vacuum (eV), pH 0
O2_LEVEL = -5.67   # O2/H2O vs vacuum (eV), pH 0
CO2_CO_LEVEL = -3.91  # CO2/CO (-0.53 V vs NHE) vs vacuum

FAMILIES = {
    "auto": "Auto-detect",
    "perovskite": "Perovskite ABX3",
    "double_perovskite": "Double perovskite A2BB'X6",
    "ruddlesden_popper": "Layered perovskite (Ruddlesden-Popper)",
    "scheelite": "Scheelite / wolframite ABO4",
    "spinel": "Spinel AB2X4",
    "garnet": "Garnet A3B2C3O12",
    "rocksalt": "Binary (rock-salt, zinc-blende, ...)",
    "2d": "2D material / monolayer",
    "heterostructure": "Heterostructure / interface",
    "layered": "Layered bulk (exfoliable)",
    "other": "Other inorganic crystal",
}

ALGORITHMS = {
    "random_forest": "Random Forest",
    "extra_trees": "Extra Trees",
    "gradient_boosting": "Gradient Boosting (HistGB)",
    "knn": "k-Nearest Neighbours",
    "ridge": "Ridge / Logistic regression (linear)",
    "mlp": "Neural network (MLP)",
}

MLIP_MODELS = {
    "mace-mp-0-small": {"label": "MACE-MP-0 small", "arg": "small", "size": "S",
                        "trained_on": "MPtrj, 1.6 M PBE/PBE+U structures", "params": "~3.8 M",
                        "license": "MIT", "cache": "20231210mace128L0_energy_epoch249model"},
    "mace-mp-0-medium": {"label": "MACE-MP-0 medium", "arg": "medium", "size": "M",
                         "trained_on": "MPtrj, 1.6 M PBE/PBE+U structures", "params": "~4.7 M",
                         "license": "MIT", "cache": "20231203mace128L1_epoch199model"},
    "mace-mpa-0-medium": {"label": "MACE-MPA-0 medium", "arg": "medium-mpa-0", "size": "L",
                          "trained_on": "MPtrj + sAlex, ~12 M structures", "params": "~9 M",
                          "license": "MIT", "cache": "macempa0mediummodel"},
    "mace-omat-0-medium": {"label": "MACE-OMAT-0 medium", "arg": "medium-omat-0", "size": "L",
                           "trained_on": "OMat24, ~100 M off-equilibrium structures", "params": "~9 M",
                           "license": "ASL (academic use)", "cache": "maceomat0mediummodel"},
    "mace-mp-0-large": {"label": "MACE-MP-0 large", "arg": "large", "size": "XL",
                        "trained_on": "MPtrj, 1.6 M structures", "params": "~16 M",
                        "license": "MIT", "cache": "MACE_MPtrj_20229model", "download": True},
}

# Python package each optional model needs, so the Models page can install it with one click.
# (import name, pip requirement, note shown to the user)
MODEL_PACKAGES = {
    "mace-": ("mace", "mace-torch", ""),
    "chgnet-0.3": ("chgnet", "chgnet", ""),
    "sevennet-0": ("sevenn", "sevenn", ""),
    "mattersim-v1": ("mattersim", "mattersim", ""),
    "orb-v2": ("orb_models", "orb-models", ""),
    "orb-v3": ("orb_models", "orb-models", ""),
    "uma-s-1": ("fairchem", "fairchem-core",
                "Needs a free HuggingFace account with access to facebook/UMA approved, and `hf auth login` once."),
    "pet-mad": ("pet_mad", "pet-mad", ""),
    "grace-2l-omat": ("tensorpotential", "tensorpotential", "Installs TensorFlow (~600 MB)."),
    "m3gnet-mp-2021": ("matgl", "matgl", ""),
    "tensornet-matpes": ("matgl", "matgl", ""),
    "alignn-ff": ("alignn", "alignn", ""),
}


def model_package(key):
    """Return (import_name, pip_requirement, note) for a model key, or None."""
    if key in MODEL_PACKAGES:
        return MODEL_PACKAGES[key]
    for prefix, v in MODEL_PACKAGES.items():
        if prefix.endswith("-") and key.startswith(prefix):
            return v
    return None


TIERS = {
    "lite": {"label": "Lite", "badge": "seconds", "models": [],
             "desc": "Composition-only ML (Random Forest). Band gap, metal/semiconductor/insulator, descriptors. "
                     "No structure needed.",
             "fmax": 0.05, "steps": 0, "eos": False, "rattle": False, "md": False},
    "small": {"label": "Small", "badge": "~10 s / structure", "models": ["mace-mp-0-small"],
              "desc": "Lite + fast MACE-MP-0 small relaxation: lattice, density, space group, energy.",
              "fmax": 0.05, "steps": 300, "eos": False, "rattle": False, "md": False},
    "medium": {"label": "Medium", "badge": "~1 min / structure", "models": ["mace-mp-0-medium"],
               "desc": "Lite + MACE-MP-0 medium tight relaxation + bulk modulus from an E-V curve.",
               "fmax": 0.02, "steps": 500, "eos": True, "rattle": False, "md": False},
    "heavy": {"label": "Heavy", "badge": "~3-5 min / structure", "models": ["mace-mpa-0-medium"],
              "desc": "Lite + MACE-MPA-0 (12 M training structures), very tight relaxation, E-V curve with "
                      "relaxed ions, symmetry-breaking stability test.",
              "fmax": 0.01, "steps": 800, "eos": True, "rattle": True, "md": False},
    "ensemble": {"label": "Ensemble (heaviest)", "badge": "~10-20 min / structure",
                 "models": ["mace-mp-0-medium", "mace-mpa-0-medium", "mace-omat-0-medium"],
                 "desc": "Heavy calculation with THREE independent models + molecular dynamics. Model "
                         "disagreement is reported as uncertainty.",
                 "fmax": 0.01, "steps": 800, "eos": True, "rattle": True, "md": True},
}

TILT_NAMES = ["Pm-3m", "P4/mbm", "I4/mcm", "Imma", "R-3c", "Pnma", "P21/n"]
TILT_GLAZER = {"Pm-3m": "a0a0a0", "P4/mbm": "a0a0c+", "I4/mcm": "a0a0c-", "Imma": "a0b-b-", "R-3c": "a-a-a-",
               "Pnma": "a-a-c+ (GdFeO3)", "P21/n": "a-a-c+ + breathing"}


def _p(label, default, lo, hi, step, unit=""):
    return {"label": label, "default": default, "min": lo, "max": hi, "step": step, "unit": unit}


# Pure-data plugin metadata mirror (no heavy imports) so the GUI can render params and columns.
PLUGINS_META = {
    "relax": {
        "id": "relax",
        "label": "Structure relaxation (positions + cell)",
        "group": "Structure",
        "needs": ["structure"],
        "after": [],
        "params": {
            "fmax": _p("Force tolerance", 0.02, 0.001, 0.2, 0.005, "eV/Å"),
            "steps": _p("Max steps", 500, 10, 2000, 50),
            "keep_symmetry": _p("Keep symmetry (1 = yes)", 1, 0, 1, 1),
            "relax_cell": _p("Relax cell (1 = yes)", 1, 0, 1, 1),
        },
        "outputs": {
            "E_atom": ("Energy per atom", "eV/atom"),
            "converged": ("Relaxation converged", ""),
            "steps": ("Relaxation steps", ""),
            "fmax": ("Residual max force", "eV/Å"),
            "pressure_GPa": ("Hydrostatic pressure", "GPa"),
            "relax_time_s": ("Relaxation wall time", "s"),
            "a": ("Lattice parameter a", "Å"),
            "b": ("Lattice parameter b", "Å"),
            "c": ("Lattice parameter c", "Å"),
            "alpha": ("Lattice angle alpha", "deg"),
            "beta": ("Lattice angle beta", "deg"),
            "gamma": ("Lattice angle gamma", "deg"),
            "V_atom": ("Volume per atom", "Å³/atom"),
            "density": ("Mass density", "g/cm³"),
            "spacegroup": ("Space group", ""),
            "sg_number": ("Space group number", ""),
            "cif": ("Relaxed CIF path", ""),
        },
        "default_in_tiers": ["small", "medium", "heavy", "ensemble"],
    },
    "eos": {
        "id": "eos",
        "label": "Equation of state (bulk modulus)",
        "group": "Mechanics",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "eos_points": _p("E-V curve points", 7, 5, 15, 2),
            "eos_strain": _p("Max volume strain", 0.06, 0.02, 0.15, 0.01),
            "eos_relax": _p("Relax ions at each volume (1 = yes)", 0, 0, 1, 1),
        },
        "outputs": {
            "B_GPa": ("Bulk modulus (Birch-Murnaghan)", "GPa"),
            "eos_points": ("E-V curve data points", "Å³, eV"),
        },
        "default_in_tiers": ["medium", "heavy", "ensemble"],
    },
    "rattle": {
        "id": "rattle",
        "label": "Symmetry-breaking rattle test",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "fmax": _p("Force tolerance", 0.02, 0.005, 0.1, 0.005, "eV/Å"),
            "steps": _p("Max steps", 600, 50, 2000, 50),
            "seed": _p("Random rattle seed", 1, 0, 100, 1),
        },
        "outputs": {
            "rattle_sg_before": ("Space group before rattle", ""),
            "rattle_sg_after": ("Space group after rattle", ""),
            "rattle_dE_meV_atom": ("Energy change after rattle", "meV/atom"),
            "rattle_stable": ("Symmetry-breaking stable", ""),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "md": {
        "id": "md",
        "label": "Molecular dynamics stability (NVT)",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "md_T": _p("Temperature", 300, 100, 1500, 50, "K"),
            "md_steps": _p("MD steps", 500, 50, 5000, 50),
            "md_dt_fs": _p("Time step", 2.0, 0.5, 5.0, 0.5, "fs"),
        },
        "outputs": {
            "md_T_K": ("Target MD temperature", "K"),
            "md_steps": ("MD steps completed", ""),
            "md_time_ps": ("MD simulation time", "ps"),
            "md_rmsd_A": ("Atomic RMSD", "Å"),
            "md_mean_T": ("Mean MD temperature", "K"),
            "md_stable": ("MD thermally stable", ""),
        },
        "default_in_tiers": ["ensemble"],
    },
    "disorder": {
        "id": "disorder",
        "label": "Disordered structure ordering",
        "group": "Structure",
        "needs": ["structure"],
        "after": [],
        "params": {
            "max_orderings": _p("Max ordered supercells", 8, 1, 32, 1),
        },
        "outputs": {
            "disorder_E_spread_eV_atom": ("Ordering energy spread", "eV/atom"),
            "n_orderings_tested": ("Orderings evaluated", ""),
            "is_disordered": ("Has partial occupancy", ""),
        },
        "default_in_tiers": ["small", "medium", "heavy", "ensemble"],
    },
    "confidence": {
        "id": "confidence",
        "label": "Applicability domain & confidence",
        "group": "Trust",
        "needs": ["composition"],
        "after": ["relax"],
        "params": {},
        "outputs": {
            "confidence": ("Prediction confidence (0-1)", ""),
            "ood_distance": ("Feature-space OOD distance", ""),
            "ood_flag": ("Out-of-distribution warning", ""),
        },
        "default_in_tiers": ["lite", "small", "medium", "heavy", "ensemble"],
    },
    "formation_energy": {
        "id": "formation_energy",
        "label": "Formation energy & hull",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "relax_refs": _p("Relax missing reference phases (1 = yes)", 1, 0, 1, 1),
            "use_mp2020": _p("Apply MP2020 anion corrections (1 = yes)", 1, 0, 1, 1),
        },
        "outputs": {
            "Ef_eV_atom": ("Formation energy", "eV/atom"),
            "E_hull_eV_atom": ("Energy above hull", "eV/atom"),
            "decomposes_to": ("Competing phases", ""),
        },
        "default_in_tiers": ["medium", "heavy", "ensemble"],
    },
    "magnetism": {
        "id": "magnetism",
        "label": "Magnetism & spin ordering",
        "group": "Magnetism",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {},
        "outputs": {
            "total_magmom_muB": ("Total magnetic moment", "μB"),
            "per_site_magmoms": ("Per-site moments", "μB"),
            "magnetic_ground_state": ("Magnetic ground state guess", ""),
        },
        "default_in_tiers": ["medium", "heavy", "ensemble"],
    },
    "structure_gap": {
        "id": "structure_gap",
        "label": "Structure-aware band gap",
        "group": "Electronic",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {},
        "outputs": {
            "struct_gap_eV": ("Structure-aware band gap", "eV"),
            "struct_gap_type": ("Gap reference type", ""),
            "gap_lite_agree": ("Agrees with Lite gap", ""),
        },
        "default_in_tiers": ["medium", "heavy", "ensemble"],
    },
    "battery": {
        "id": "battery",
        "label": "Battery voltage, capacity & diffusion",
        "group": "Energy",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "working_ion": {"label": "Working ion", "default": "auto", "options": ["auto", "Li", "Na", "K", "Mg", "Zn"]},
            "neb_images": _p("NEB images", 5, 3, 9, 2),
        },
        "outputs": {
            "battery_active": ("Battery active (mobile ion present)", ""),
            "working_ion": ("Working ion", ""),
            "avg_voltage_V": ("Average voltage", "V"),
            "capacity_mAh_g": ("Theoretical capacity", "mAh/g"),
            "vol_change_pct": ("Volume change", "%"),
            "hop_barrier_eV": ("Ion migration barrier", "eV"),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "catalysis": {
        "id": "catalysis",
        "label": "Surfaces & adsorption (HER/OER)",
        "group": "Catalysis",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "miller_max": _p("Max Miller index", 1, 1, 2, 1),
            "vacuum_A": _p("Slab vacuum", 10.0, 8.0, 15.0, 1.0, "Å"),
            "adsorb_steps": _p("Adsorbate relax steps", 30, 10, 100, 10),
        },
        "outputs": {
            "surface_energy_J_m2": ("Surface energy", "J/m²"),
            "dG_H_eV": ("Hydrogen adsorption free energy ΔG_H*", "eV"),
            "oer_overpotential_V": ("OER overpotential η (Nørskov)", "V"),
            "catalysis_facet": ("Evaluated surface facet", ""),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "defects": {
        "id": "defects",
        "label": "Point defects (vacancy formation)",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "supercell_min_A": _p("Min supercell size", 6.0, 4.0, 12.0, 1.0, "Å"),
            "relax_defect": _p("Relax defect cell (1 = yes)", 1, 0, 1, 1),
            "steps": _p("Max defect relax steps", 30, 10, 100, 10),
        },
        "outputs": {
            "min_E_vac_eV": ("Lowest neutral vacancy energy", "eV"),
            "O_vac_eV": ("Oxygen vacancy energy", "eV"),
            "reducibility_index": ("Oxide reducibility index", ""),
            "E_vac_by_species": ("Vacancy energy by element", "eV"),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "elastic": {
        "id": "elastic",
        "label": "Elastic tensor & mechanics",
        "group": "Mechanics",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "strain_mag": _p("Strain magnitude", 0.01, 0.002, 0.03, 0.002),
            "relax_ions": _p("Relax ions per strain (1 = yes)", 1, 0, 1, 1),
        },
        "outputs": {
            "C11_GPa": ("Elastic constant C11", "GPa"),
            "C12_GPa": ("Elastic constant C12", "GPa"),
            "C44_GPa": ("Elastic constant C44", "GPa"),
            "B_VRH_GPa": ("Bulk modulus (Voigt-Reuss-Hill)", "GPa"),
            "G_VRH_GPa": ("Shear modulus (Voigt-Reuss-Hill)", "GPa"),
            "E_VRH_GPa": ("Young's modulus (VRH)", "GPa"),
            "poisson_nu": ("Poisson ratio", ""),
            "pugh_ratio": ("Pugh ratio (B/G)", ""),
            "H_chen_GPa": ("Vickers hardness (Chen model)", "GPa"),
            "born_stable": ("Born mechanical stability", ""),
            "debye_T_elastic_K": ("Elastic Debye temperature", "K"),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "phonons": {
        "id": "phonons",
        "label": "Phonons (dynamical stability)",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "supercell": _p("Supercell size", 2, 1, 4, 1),
            "displacement_A": _p("Finite displacement", 0.02, 0.005, 0.05, 0.005, "Å"),
        },
        "outputs": {
            "min_freq_THz": ("Lowest phonon frequency", "THz"),
            "dyn_stable": ("Dynamically stable", ""),
            "debye_T_K": ("Phonon Debye temperature", "K"),
            "F_vib_300K_eV_atom": ("Vibrational free energy (300 K)", "eV/atom"),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "thermal": {
        "id": "thermal",
        "label": "Thermal expansion, Cp & thermal conductivity",
        "group": "Thermal",
        "needs": ["relaxed_structure"],
        "after": ["relax", "phonons", "elastic"],
        "params": {
            "T_K": _p("Target temperature", 300, 100, 1500, 50, "K"),
        },
        "outputs": {
            "alpha_V_1e5_K": ("Volumetric thermal expansion α_V", "10⁻⁵ K⁻¹"),
            "Cp_J_mol_K": ("Heat capacity Cp (per atom-mol)", "J/(mol·K)"),
            "kappa_L_W_mK": ("Lattice thermal conductivity κ_L (Slack est.)", "W/(m·K)"),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "dispersion": {
        "id": "dispersion",
        "label": "van der Waals / D3 dispersion",
        "group": "Stability",
        "needs": ["relaxed_structure"],
        "after": ["relax"],
        "params": {
            "rcut_A": _p("Dispersion cutoff", 12.0, 6.0, 20.0, 1.0, "Å"),
        },
        "outputs": {
            "E_disp_eV_atom": ("Dispersion energy per atom", "eV/atom"),
            "E_disp_total_eV": ("Total dispersion energy", "eV"),
            "disp_method": ("Dispersion method", ""),
            "vdw_significant": ("Significant vdW contribution", ""),
        },
        "default_in_tiers": ["heavy", "ensemble"],
    },
    "hubbard_u": {
        "id": "hubbard_u",
        "label": "Hubbard U/V parameters (HubbardML / DFT+U)",
        "group": "Electronic",
        "needs": ["structure"],
        "after": ["relax"],
        "params": {},
        "outputs": {
            "hubbard_U_eV": ("Recommended Hubbard U per element", "eV"),
            "hubbard_U_source": ("Hubbard U source", ""),
            "hubbard_U_needed": ("Correlated d/f species present", ""),
        },
        "default_in_tiers": ["medium", "heavy", "ensemble"],
    },
}
