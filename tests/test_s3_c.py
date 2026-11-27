"""Tests for WP S3-C: VASP bridge in (vasprun.xml / OUTCAR import, parity, extxyz export)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
from ase.io import read as ase_read

from matscreen.bridges.vasp_in import (
    _EV_A3_TO_GPA,
    export_dft_dataset,
    import_vasp_runs,
    parse_vasp_folder,
)


def _make_atoms(formula: str = "MgO", energy: float = -12.0, fz: float = 0.05) -> Atoms:
    """Build a tiny 2-atom Atoms object with a SinglePointCalculator."""
    if formula == "MgO":
        atoms = Atoms("MgO", positions=[[0, 0, 0], [0, 0, 2.1]], cell=[4.2, 4.2, 4.2], pbc=True)
    else:
        atoms = Atoms("CaO", positions=[[0, 0, 0], [0, 0, 2.4]], cell=[4.8, 4.8, 4.8], pbc=True)
    forces = np.array([[0.0, 0.0, -fz], [0.0, 0.0, fz]], dtype=float)
    stress_gpa = np.array([1.6021766208, 1.6021766208, 1.6021766208, 0.0, 0.0, 0.0], dtype=float)
    stress_ev_a3 = stress_gpa / _EV_A3_TO_GPA
    atoms.calc = SinglePointCalculator(atoms, energy=energy, forces=forces, stress=stress_ev_a3)
    atoms.info["converged"] = True
    return atoms


class TestVaspBridgeIn(unittest.TestCase):
    def test_parse_vasp_folder_outcar_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "MgO_run"
            run_dir.mkdir()
            (run_dir / "OUTCAR").write_text("dummy outcar\n", encoding="utf-8")

            atoms = _make_atoms("MgO", energy=-12.0, fz=0.04)
            with patch("ase.io.read", return_value=atoms):
                res = parse_vasp_folder(run_dir)

            expected_keys = {
                "formula",
                "natoms",
                "dft_energy_eV",
                "dft_E_atom_eV",
                "dft_fmax_eV_A",
                "dft_forces",
                "dft_stress_GPa",
                "dft_band_gap_eV",
                "dft_magmom_muB",
                "dft_converged",
                "path",
            }
            self.assertEqual(set(res.keys()), expected_keys)
            self.assertEqual(res["formula"], "MgO")
            self.assertEqual(res["natoms"], 2)
            self.assertAlmostEqual(res["dft_energy_eV"], -12.0)
            self.assertAlmostEqual(res["dft_E_atom_eV"], -6.0)
            self.assertAlmostEqual(res["dft_fmax_eV_A"], 0.04)
            self.assertAlmostEqual(res["dft_stress_GPa"][0], 1.6021766208, places=4)
            self.assertTrue(res["dft_converged"])
            self.assertEqual(res["path"], str(run_dir))

    def test_import_vasp_runs_and_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d1 = root / "batch1" / "MgO_run"
            d2 = root / "batch2" / "CaO_run"
            d1.mkdir(parents=True)
            d2.mkdir(parents=True)
            (d1 / "OUTCAR").write_text("dummy\n", encoding="utf-8")
            (d2 / "OUTCAR").write_text("dummy\n", encoding="utf-8")

            a1 = _make_atoms("MgO", energy=-12.0, fz=0.05)  # E_atom = -6.0, fmax = 0.05
            a2 = _make_atoms("CaO", energy=-14.0, fz=0.10)  # E_atom = -7.0, fmax = 0.10

            def fake_read(path_str: str, index: int = -1):
                return a1 if "MgO_run" in path_str else a2

            ml_results = [
                {"name": "MgO_run", "formula": "MgO", "E_atom": -5.9, "fmax": 0.06},
                {"name": "CaO_other", "formula": "CaO", "E_atom": -7.3, "fmax": 0.07},
            ]

            with patch("ase.io.read", side_effect=fake_read):
                summary = import_vasp_runs(root, ml_results=ml_results)

            self.assertEqual(summary["n_matched"], 2)
            self.assertEqual(len(summary["pairs"]), 2)
            # Errors in E_atom: +0.1 and -0.3 -> MAE = 0.2, RMSE = sqrt((0.01 + 0.09)/2) = sqrt(0.05)
            self.assertAlmostEqual(summary["E_atom_MAE_eV"], 0.2, places=6)
            self.assertAlmostEqual(summary["E_atom_RMSE_eV"], np.sqrt(0.05), places=6)
            # Errors in fmax: +0.01 and -0.03 -> MAE = 0.02
            self.assertAlmostEqual(summary["fmax_MAE_eV_A"], 0.02, places=6)

    def test_export_dft_dataset_extxyz(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir = root / "MgO_run"
            run_dir.mkdir()
            (run_dir / "OUTCAR").write_text("dummy\n", encoding="utf-8")
            out_xyz = root / "out" / "dft_dataset.extxyz"

            atoms = _make_atoms("MgO", energy=-12.0, fz=0.05)
            with patch("ase.io.read", return_value=atoms):
                parsed = parse_vasp_folder(run_dir)
                export_dft_dataset([parsed], out_xyz)

            self.assertTrue(out_xyz.is_file())
            frames = ase_read(str(out_xyz), index=":")
            self.assertEqual(len(frames), 1)
            self.assertAlmostEqual(frames[0].get_potential_energy(), -12.0, places=5)
            self.assertAlmostEqual(frames[0].get_forces()[1][2], 0.05, places=5)
            self.assertAlmostEqual(frames[0].get_stress()[0] * _EV_A3_TO_GPA, 1.6021766208, places=3)


if __name__ == "__main__":
    unittest.main()
