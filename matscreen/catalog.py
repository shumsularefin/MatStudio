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
                        "license": "MIT", "cache": "MACE_MPtrj_2022.9.model", "download": True},
}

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
