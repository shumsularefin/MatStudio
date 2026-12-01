"""Tests for Priority 3-4: training_configs (NequIP/Allegro/DeePMD) and hubbard_u plugin."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ase.io import read

ROOT = Path(__file__).resolve().parent.parent


class TestPriority3And4(unittest.TestCase):
    def test_training_config_writers(self):
        from matscreen.training_configs import write_allegro_config, write_deepmd_config, write_nequip_config

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            ny = write_nequip_config("train.extxyz", tdir / "nequip.yaml", ["Sr", "Ti", "O"])
            ay = write_allegro_config("train.extxyz", tdir / "allegro.yaml", ["Sr", "Ti", "O"])
            dj = write_deepmd_config(["Sr", "Ti", "O"], ["sys1"], tdir / "deepmd.json")
            self.assertIn("chemical_symbols: [Sr, Ti, O]", ny.read_text(encoding="utf-8"))
            self.assertIn("allegro.model.Allegro", ay.read_text(encoding="utf-8"))
            data = json.loads(dj.read_text(encoding="utf-8"))
            self.assertEqual(data["model"]["type_map"], ["Sr", "Ti", "O"])

    def test_hubbard_u_plugin_ndcuo3_and_si(self):
        from matscreen.properties import get_plugin

        plug = get_plugin("hubbard_u")
        self.assertIsNotNone(plug)

        class Ctx:
            def __init__(self, atoms):
                self.atoms = atoms
                self.relaxed = atoms
                self.warnings = []

        ndcuo3 = read(str(ROOT / "examples" / "structures" / "NdCuO3_Pnma_VASP-FM.vasp"))
        ctx1 = Ctx(ndcuo3)
        res1 = plug.run(ctx1)
        self.assertTrue(res1["hubbard_U_needed"])
        umap = json.loads(res1["hubbard_U_eV"])
        self.assertIn("Cu", umap)
        self.assertIn("Nd", umap)
        self.assertGreater(umap["Cu"], 0.0)

        si = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        ctx2 = Ctx(si)
        res2 = plug.run(ctx2)
        self.assertFalse(res2["hubbard_U_needed"])


if __name__ == "__main__":
    unittest.main()
