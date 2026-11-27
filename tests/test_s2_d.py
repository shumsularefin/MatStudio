"""Tests for WP S2-D: battery intercalation & ion-hop plugin."""
from __future__ import annotations

import unittest
from pathlib import Path

from ase import Atoms
from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


def _make_layered_licoo2() -> Atoms:
    """Construct a synthetic R-3m layered LiCoO2 (hexagonal 12-atom cell)."""
    from pymatgen.core import Lattice, Structure
    from pymatgen.io.ase import AseAtomsAdaptor

    lat = Lattice.hexagonal(2.816, 14.054)
    st = Structure.from_spacegroup(
        "R-3m",
        lat,
        ["Li", "Co", "O"],
        [[0.0, 0.0, 0.0], [0.0, 0.0, 0.5], [0.0, 0.0, 0.2395]],
    )
    return AseAtomsAdaptor.get_atoms(st)


class TestBatteryPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")

    def _run_battery(self, atoms: Atoms, name: str, relax_first: bool = True) -> tuple[dict, list[str]]:
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"], "fmax": 0.05, "steps": 20},
            params={"fmax": 0.05, "steps": 20},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name=name,
        )
        if relax_first:
            run_relax(ctx)
        plug = get_plugin("battery")
        ctx.params = {"working_ion": "auto", "neb_images": 5}
        return plug.run(ctx), warnings

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("battery")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "battery")
        self.assertEqual(meta["group"], "Energy")
        self.assertIn("relaxed_structure", meta["needs"])
        self.assertIn("relax", meta["after"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        for key in (
            "battery_active",
            "working_ion",
            "avg_voltage_V",
            "capacity_mAh_g",
            "vol_change_pct",
            "hop_barrier_eV",
        ):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertEqual(run_order(["battery", "relax"]), ["relax", "battery"])

    def test_srtio3_inactive(self) -> None:
        atoms = read(STRUCTS / "SrTiO3_cubic.cif")
        out, _ = self._run_battery(atoms, "SrTiO3_cubic", relax_first=False)
        self.assertFalse(out["battery_active"])
        self.assertEqual(out["working_ion"], "")

    def test_licoo2_voltage_capacity_barrier(self) -> None:
        atoms = _make_layered_licoo2()
        self.assertEqual(len(atoms), 12)
        out, warnings = self._run_battery(atoms, "LiCoO2", relax_first=True)
        self.assertTrue(out["battery_active"])
        self.assertEqual(out["working_ion"], "Li")
        self.assertGreaterEqual(out["avg_voltage_V"], 2.0)
        self.assertLessEqual(out["avg_voltage_V"], 5.0)
        self.assertGreater(out["capacity_mAh_g"], 100.0)
        self.assertIsInstance(out["vol_change_pct"], float)
        self.assertGreaterEqual(out["hop_barrier_eV"], 0.0)
        self.assertTrue(any("MLIP" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
