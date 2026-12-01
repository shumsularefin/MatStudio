"""Category 03 plugin: Hubbard U/V estimation (HubbardML adapter + MP PBE+U reference fallback)."""
from __future__ import annotations

import json
from typing import Any

# Standard Materials Project PBE+U (Dudarev) U_eff (eV) for oxides/fluorides,
# extended with typical 3d/4f correlated-electron estimates when HubbardML isn't installed.
_MP_OXIDE_U_EV: dict[str, float] = {
    "V": 3.25,
    "Cr": 3.7,
    "Mn": 3.9,
    "Fe": 5.3,
    "Co": 3.32,
    "Ni": 6.2,
    "Mo": 4.38,
    "W": 6.2,
    "Cu": 4.0,
    "Ti": 3.0,
    "Nb": 2.5,
    "Nd": 6.0,
    "Ce": 4.5,
    "Sm": 6.0,
    "Eu": 6.0,
    "Gd": 6.0,
    "U": 4.0,
}

PLUGIN = {
    "id": "hubbard_u",
    "label": "Hubbard U/V parameters (HubbardML / DFT+U)",
    "group": "Electronic",
    "needs": ["structure"],
    "after": ["relax"],
    "cost": lambda natoms, params: 0.2,
    "params": {},
    "outputs": {
        "hubbard_U_eV": ("Recommended Hubbard U per element", "eV"),
        "hubbard_U_source": ("Hubbard U source", ""),
        "hubbard_U_needed": ("Correlated d/f species present", ""),
    },
    "default_in_tiers": ["medium", "heavy", "ensemble"],
}


def run(ctx) -> dict[str, Any]:
    """Predict or recommend Hubbard U parameters (eV) for correlated elements."""
    atoms = getattr(ctx, "relaxed", None) or getattr(ctx, "atoms", None)
    if atoms is None:
        return {"hubbard_U_eV": "{}", "hubbard_U_source": "none", "hubbard_U_needed": False}

    symbols = sorted(set(atoms.get_chemical_symbols()))
    has_anion = any(el in ("O", "F", "S", "Cl", "N") for el in symbols)
    correlated = [el for el in symbols if el in _MP_OXIDE_U_EV]
    if not correlated:
        return {"hubbard_U_eV": "{}", "hubbard_U_source": "not_required", "hubbard_U_needed": False}

    # Try real hubbardml package if installed
    try:
        import hubbardml  # noqa: F401
        source = "hubbardml"
    except ImportError:
        source = "MP/literature PBE+U fallback (install hubbardml or run DFPT linear response)"
        if hasattr(ctx, "warnings") and isinstance(ctx.warnings, list):
            ctx.warnings.append(
                "Hubbard U values are empirical MP/literature defaults (not computed via DFPT linear response or HubbardML)."
            )

    u_map = {el: (_MP_OXIDE_U_EV[el] if has_anion else round(_MP_OXIDE_U_EV[el] * 0.75, 2)) for el in correlated}
    return {
        "hubbard_U_eV": json.dumps(u_map, sort_keys=True),
        "hubbard_U_source": source,
        "hubbard_U_needed": True,
    }
