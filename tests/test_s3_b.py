"""Unit tests for WP S3-B: VASP bridge out and Quantum ESPRESSO input template."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ase.io import read

from matscreen.bridges import write_qe_input, write_vasp_inputs

ROOT = Path(__file__).resolve().parent.parent
SRTIO3 = ROOT / "examples" / "structures" / "SrTiO3_cubic.cif"
NDCUO3 = ROOT / "examples" / "structures" / "NdCuO3_Pnma_VASP-FM.vasp"


class TestVaspBridgeOut(unittest.TestCase):
    def test_srtio3_vasp_inputs(self):
        atoms = read(str(SRTIO3))
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "SrTiO3"
            files = write_vasp_inputs(atoms, out_dir, task="relax", kppra=1000)

            for fname in ("POSCAR", "INCAR", "KPOINTS", "POTCAR.spec", "README.txt"):
                self.assertIn(fname, files)
                self.assertTrue(files[fname].exists(), f"Missing {fname}")

            incar = files["INCAR"].read_text(encoding="utf-8")
            self.assertIn("ENCUT = 520", incar)
            self.assertIn("EDIFF = 1e-5", incar)
            self.assertIn("ISPIN = 1", incar)
            self.assertNotIn("LDAU = .TRUE.", incar)

            kpts = files["KPOINTS"].read_text(encoding="utf-8")
            self.assertIn("Gamma", kpts)

            potspec = files["POTCAR.spec"].read_text(encoding="utf-8")
            self.assertIn("PAW_PBE", potspec)
            self.assertIn("Sr_sv", potspec)
            self.assertIn("Ti_sv", potspec)
            self.assertFalse((out_dir / "POTCAR").exists(), "Must never fake proprietary POTCAR")

            poscar_atoms = read(str(files["POSCAR"]), format="vasp")
            self.assertEqual(len(poscar_atoms), len(atoms))

    def test_ndcuo3_magnetic_ldau_and_qe(self):
        atoms = read(str(NDCUO3))
        row = {
            "name": "NdCuO3_Pnma",
            "spacegroup": "Pnma",
            "e_class": "insulator",
            "gap_eV": 1.2,
            "score": 78.5,
            "E_hull_eV_atom": 0.04,
            "flags": {"magnetic_ions": ["Cu", "Nd"]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "NdCuO3"
            files = write_vasp_inputs(atoms, out_dir, task="relax", row=row, kppra=1000)

            incar = files["INCAR"].read_text(encoding="utf-8")
            self.assertIn("ISPIN = 2", incar)
            self.assertIn("MAGMOM =", incar)
            self.assertIn("LDAU = .TRUE.", incar)
            self.assertIn("LDAUU =", incar)
            self.assertIn("LDAUJ =", incar)
            self.assertIn("LMAXMIX = 6", incar)

            potspec = files["POTCAR.spec"].read_text(encoding="utf-8")
            self.assertIn("Cu_pv", potspec)
            self.assertIn("Nd_3", potspec)

            readme = files["README.txt"].read_text(encoding="utf-8")
            self.assertIn("NdCuO3_Pnma", readme)
            self.assertIn("ISPIN=2", readme)

            qe_path = write_qe_input(atoms, out_dir, task="vc-relax", row=row, kppra=1000)
            self.assertTrue(qe_path.exists())
            qe_text = qe_path.read_text(encoding="utf-8")
            self.assertIn("calculation = 'vc-relax'", qe_text)
            self.assertIn("nspin = 2", qe_text)
            self.assertIn("ATOMIC_POSITIONS (crystal)", qe_text)
            self.assertIn("K_POINTS (automatic)", qe_text)

    def test_metal_smearing_and_static_task(self):
        atoms = read(str(SRTIO3))
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "metal_static"
            files = write_vasp_inputs(atoms, out_dir, task="static", is_metal=True, kppra=500)
            incar = files["INCAR"].read_text(encoding="utf-8")
            self.assertIn("NSW = 0", incar)
            self.assertIn("ISMEAR = 1", incar)
            self.assertIn("SIGMA = 0.2", incar)


if __name__ == "__main__":
    unittest.main()
