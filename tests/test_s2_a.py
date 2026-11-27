"""Tests for WP S2-A: phonons (dynamical stability) plugin."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import get_plugin, run_order
from matscreen.properties.relax import run as run_relax

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestPhononsPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.out_dir = Path(cls.tmpdir.name) / "out"
        cls.out_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def test_plugin_metadata_and_order(self) -> None:
        plug = get_plugin("phonons")
        meta = plug.PLUGIN
        self.assertEqual(meta["id"], "phonons")
        self.assertEqual(meta["label"], "Phonons (dynamical stability)")
        self.assertEqual(meta["group"], "Stability")
        self.assertEqual(meta["needs"], ["relaxed_structure"])
        self.assertEqual(meta["after"], ["relax"])
        self.assertEqual(meta["default_in_tiers"], ["heavy", "ensemble"])
        for key in ("min_freq_THz", "dyn_stable", "debye_T_K", "F_vib_300K_eV_atom"):
            self.assertIn(key, meta["outputs"])
            self.assertEqual(len(meta["outputs"][key]), 2)
        self.assertIn("supercell", meta["params"])
        self.assertIn("displacement_A", meta["params"])
        self.assertEqual(run_order(["phonons", "relax"]), ["relax", "phonons"])

    def test_si_diamond_phonons_and_dos_file(self) -> None:
        atoms = read(STRUCTS / "Si_diamond.cif")
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"], "fmax": 0.01, "steps": 40},
            params={"fmax": 0.01, "steps": 40},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=self.out_dir,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="Si_diamond",
        )
        run_relax(ctx)
        plug = get_plugin("phonons")
        ctx.params = {"supercell": 1, "displacement_A": 0.02}
        out = plug.run(ctx)

        self.assertTrue(out["dyn_stable"])
        self.assertGreater(out["min_freq_THz"], -0.15)
        self.assertTrue(math.isfinite(out["F_vib_300K_eV_atom"]))
        self.assertGreater(out["debye_T_K"], 0.0)
        dos_file = self.out_dir / "phonon_dos.dat"
        self.assertTrue(dos_file.exists())
        lines = dos_file.read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(lines), 10)


if __name__ == "__main__":
    unittest.main()
