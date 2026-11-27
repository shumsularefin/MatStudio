"""Tests for offline chemical-system hull snapshot builder & importer."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
from pymatgen.core import Composition
from pymatgen.entries.computed_entries import ComputedStructureEntry

STRUCTS = Path(__file__).resolve().parent.parent / "examples" / "structures"


class TestHullBuilder(unittest.TestCase):
    def test_import_safety(self) -> None:
        code = (
            "import sys; import matscreen.hull_builder; "
            "heavy = [m for m in ('torch', 'mace', 'pymatgen', 'ase') if m in sys.modules]; "
            "assert not heavy, f'Heavy modules imported at top level: {heavy}'"
        )
        res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_build_load_and_merge_roundtrip(self) -> None:
        from matscreen.hull_builder import (
            build_hull_snapshot_from_structures,
            load_hull_snapshot,
            merge_competing_entries,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            s_dir = tmp_path / "structs"
            s_dir.mkdir()
            shutil.copy2(STRUCTS / "SrTiO3_cubic.cif", s_dir / "SrTiO3_cubic.cif")
            shutil.copy2(STRUCTS / "Si_diamond.cif", s_dir / "Si_diamond.cif")

            snap_path = tmp_path / "hull_snapshot.json"
            built = build_hull_snapshot_from_structures(
                s_dir,
                model_key="mace-mp-0-small",
                out_path=snap_path,
                device="cpu",
                dtype="float32",
                relax=False,
            )
            self.assertTrue(snap_path.exists())
            self.assertEqual(len(built["entries"]), 2)

            loaded = load_hull_snapshot(snap_path)
            self.assertEqual(loaded["model_key"], "mace-mp-0-small")
            self.assertEqual(len(loaded["entries"]), 2)

            sr_ti_o = merge_competing_entries("Sr-Ti-O", loaded)
            self.assertEqual(len(sr_ti_o), 1)
            self.assertIsInstance(sr_ti_o[0], ComputedStructureEntry)
            self.assertEqual(sr_ti_o[0].composition.reduced_formula, "SrTiO3")

            si_only = merge_competing_entries("Si", loaded)
            self.assertEqual(len(si_only), 1)
            self.assertIsInstance(si_only[0], (PDEntry, ComputedStructureEntry))
            self.assertEqual(si_only[0].composition.reduced_formula, "Si")

            all_entries = merge_competing_entries(["Sr", "Ti", "O", "Si"], loaded)
            self.assertEqual(len(all_entries), 2)

            empty = merge_competing_entries("Nd-Cu-O", loaded)
            self.assertEqual(empty, [])

            # Verify entries work directly in pymatgen PhaseDiagram
            pd_entries = sr_ti_o + [
                PDEntry(Composition("Sr"), -2.0),
                PDEntry(Composition("Ti"), -7.0),
                PDEntry(Composition("O"), -4.0),
            ]
            pd = PhaseDiagram(pd_entries)
            self.assertIsNotNone(pd.get_form_energy_per_atom(sr_ti_o[0]))

    def test_merge_with_custom_calc_fn(self) -> None:
        from matscreen.hull_builder import (
            build_hull_snapshot_from_structures,
            merge_competing_entries,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            s_dir = tmp_path / "structs"
            s_dir.mkdir()
            shutil.copy2(STRUCTS / "Si_diamond.cif", s_dir / "Si_diamond.cif")

            snap_path = tmp_path / "hull_snapshot.json"
            snap = build_hull_snapshot_from_structures(
                s_dir,
                model_key="mace-mp-0-small",
                out_path=snap_path,
                device="cpu",
                dtype="float32",
                relax=False,
            )

            entries = merge_competing_entries(
                "Si",
                snap,
                calc_fn=lambda atoms: -5.0 * len(atoms),
                use_mp2020=False,
            )
            self.assertEqual(len(entries), 1)
            self.assertAlmostEqual(entries[0].energy_per_atom, -5.0, places=6)


if __name__ == "__main__":
    unittest.main()
