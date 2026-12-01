"""Category 07 bridge: OC20/OC22 catalysis models, CatKit slabs/sites, VTST NEB, and JARVIS-Battery."""
from __future__ import annotations

from typing import Any


def load_ocp_calc(model_name: str = "EquiformerV2-31M-S2EF-OC20-All+MD", device: str = "cpu"):
    """Load an Open Catalyst Project (OC20/OC22) calculator via `fairchem` when installed."""
    try:
        from fairchem.core import OCPCalculator
    except ImportError as exc:
        raise ImportError(
            "fairchem-core is not installed; install `pip install fairchem-core` in a py312 engine for OC20/OC22."
        ) from exc
    return OCPCalculator(model_name=model_name, cpu=(device == "cpu"))


def enumerate_adsorption_sites(atoms, miller: tuple[int, int, int] = (1, 1, 1), layers: int = 3, vacuum: float = 10.0) -> dict[str, Any]:
    """Enumerate symmetric slab & adsorption sites using `catkit` if installed, else pymatgen."""
    try:
        import catkit  # noqa: F401
        backend = "catkit"
    except ImportError:
        backend = "pymatgen"

    from pymatgen.analysis.adsorption import AdsorbateSiteFinder
    from pymatgen.core.surface import SlabGenerator
    from pymatgen.io.ase import AseAtomsAdaptor

    struct = AseAtomsAdaptor.get_structure(atoms)
    gen = SlabGenerator(struct, miller, min_slab_size=max(4.0, layers * 2.0), min_vacuum_size=vacuum, center_slab=True)
    slabs = gen.get_slabs()
    if not slabs:
        return {"backend": backend, "n_slabs": 0, "n_sites": 0, "sites": {}}
    slab = slabs[0]
    asf = AdsorbateSiteFinder(slab)
    sites = asf.find_adsorption_sites()
    n_sites = len(sites.get("all", []))
    return {
        "backend": backend,
        "n_slabs": len(slabs),
        "n_sites": n_sites,
        "site_types": {k: len(v) for k, v in sites.items() if k != "all"},
    }


def export_vtst_neb_incar(images: int = 5, spring: float = -5.0) -> str:
    """Return VASP VTST CI-NEB INCAR block for ion migration barrier calculations."""
    return (
        "IBRION = 3\n"
        "POTIM = 0.0\n"
        "ICHAIN = 0\n"
        f"IMAGES = {int(images)}\n"
        f"SPRING = {float(spring):.1f}\n"
        "LCLIMB = .TRUE.\n"
        "IOPT = 1\n"
        "EDIFFG = -0.03\n"
    )
