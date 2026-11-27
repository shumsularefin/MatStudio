"""Builds the example structures shipped in examples/structures (run once)."""
from pathlib import Path
from ase.build import bulk, mx2, stack
from ase.spacegroup import crystal
from ase.io import write

out = Path(__file__).resolve().parents[1] / "examples" / "structures"
out.mkdir(parents=True, exist_ok=True)
write(out / "SrTiO3_cubic.cif", crystal(["Sr", "Ti", "O"], [(0.5, 0.5, 0.5), (0, 0, 0), (0.5, 0, 0)], spacegroup=221, cellpar=[3.905] * 3 + [90] * 3))
# CaWO4 scheelite, I4_1/a (No. 88, origin choice 2), Zalkin & Templeton 1964
write(out / "CaWO4_scheelite.cif", crystal(["Ca", "W", "O"], [(0, 0.25, 0.625), (0, 0.25, 0.125), (0.1507, 0.0086, 0.2106)],
                                           spacegroup=88, setting=2, cellpar=[5.243, 5.243, 11.376, 90, 90, 90]))
write(out / "Si_diamond.cif", bulk("Si", "diamond", a=5.431))
write(out / "Cu_fcc.cif", bulk("Cu", "fcc", a=3.615))
write(out / "MoS2_monolayer.cif", mx2("MoS2", a=3.18, thickness=3.19, vacuum=9))
m = mx2("MoS2", a=3.17, vacuum=0); w = mx2("WS2", a=3.17, vacuum=0)
m.cell[2, 2] = w.cell[2, 2] = 6.2
h = stack(m, w, axis=2); h.center(vacuum=9, axis=2)
write(out / "MoS2-WS2_heterostructure.cif", h)
print("written:", *sorted(p.name for p in out.iterdir()))
