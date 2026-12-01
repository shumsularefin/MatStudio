"""Tests for Category 02 property predictors (CGCNN, CrabNet, ALIGNN, MEGNet) and Category 06 bridges."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestPropsAndBridges(unittest.TestCase):
    def test_import_safety_no_heavy_top_level_imports(self):
        """Importing property_models and thermoelectric_optical must not load heavy ML/DFT libraries."""
        for mod in (
            "matscreen.models.property_models",
            "matscreen.bridges.thermoelectric_optical",
        ):
            code = (
                f"import sys; import {mod}; "
                "bad = [m for m in ('numpy', 'torch', 'pymatgen', 'ase', 'matgl', 'alignn', "
                "'cgcnn', 'crabnet', 'pytorch_lightning', 'BoltzTraP2', 'pyprocar', 'amset') "
                "if m in sys.modules]; "
                f"assert not bad, f'{mod} imported forbidden modules: {{bad}}'"
            )
            res = subprocess.run(
                [sys.executable, "-X", "utf8", "-c", code],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_property_collections_coverage(self):
        from matscreen.models import property_models

        cols = property_models.PROPERTY_COLLECTIONS
        expected_cgcnn = {
            "cgcnn_band_gap",
            "cgcnn_formation_e",
            "cgcnn_final_e",
            "cgcnn_bulk_modulus",
            "cgcnn_shear_modulus",
            "cgcnn_poisson_ratio",
            "cgcnn_efermi",
            "cgcnn_semi_metal",
            "cgcnn_custom",
        }
        expected_other = {
            "alignn_optb88_gap",
            "alignn_mbj_gap",
            "alignn_formation_e",
            "alignn_bulk_modulus",
            "alignn_shear_modulus",
            "megnet_mp_eform",
            "megnet_mp_bandgap",
            "crabnet_custom",
        }
        self.assertTrue(expected_cgcnn.issubset(cols.keys()))
        self.assertTrue(expected_other.issubset(cols.keys()))
        self.assertEqual(cols["alignn_shear_modulus"]["jarvis_model"], "jv_shear_modulus_gv_alignn")
        self.assertEqual(cols["megnet_mp_bandgap"]["matgl_model"], "MEGNet-MP-2019.4.1-BandGap-mfi")

        listed_ids = {item["id"] for item in property_models.list_property_models()}
        self.assertTrue((expected_cgcnn | expected_other).issubset(listed_ids))

    def test_offline_cgcnn_cache_locations(self):
        repo_cache = ROOT / "models_cache" / "cgcnn"
        home_cache = Path.home() / ".matscreen" / "models" / "cgcnn"
        expected_files = {
            "atom_init.json",
            "band-gap.pth.tar",
            "bulk-moduli.pth.tar",
            "efermi.pth.tar",
            "final-energy-per-atom.pth.tar",
            "formation-energy-per-atom.pth.tar",
            "poisson-ratio.pth.tar",
            "semi-metal-classification.pth.tar",
            "shear-moduli.pth.tar",
        }
        for cache_dir in (repo_cache, home_cache):
            self.assertTrue(cache_dir.is_dir(), f"Missing CGCNN cache dir: {cache_dir}")
            present = {p.name for p in cache_dir.iterdir() if p.is_file()}
            self.assertTrue(expected_files.issubset(present), f"Missing files in {cache_dir}: {expected_files - present}")

    def test_cgcnn_offline_inference_nacl_si_cu(self):
        from ase.io import read as ase_read
        from pymatgen.core import Lattice, Structure
        from matscreen.models import property_models

        nacl = Structure.from_spacegroup(
            "Fm-3m",
            Lattice.cubic(5.64),
            ["Na", "Cl"],
            [[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]],
        )
        si_ase = ase_read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        cu_struct = Structure.from_file(str(ROOT / "examples" / "structures" / "Cu_fcc.cif"))

        # Band gap (NaCl insulator > Si semiconductor)
        gap_nacl = property_models.predict_property("cgcnn_band_gap", nacl)
        gap_si = property_models.predict_property("cgcnn_band_gap", si_ase)
        self.assertGreater(gap_si["gap_eV"], 0.3)
        self.assertGreater(gap_nacl["gap_eV"], gap_si["gap_eV"])

        # Formation energy (NaCl strongly exothermic, Si elemental ~0)
        ef_nacl = property_models.predict_property("cgcnn_formation_e", nacl)
        ef_si = property_models.predict_property("cgcnn_formation_e", si_ase)
        self.assertLess(ef_nacl["Ef_eV_atom"], -1.0)
        self.assertLess(abs(ef_si["Ef_eV_atom"]), 0.5)

        # Final energy per atom
        etot_si = property_models.predict_property("cgcnn_final_e", si_ase)
        self.assertLess(etot_si["E_eV_atom"], -1.0)

        # Bulk & shear moduli (converted from log10(GPa) to GPa)
        k_nacl = property_models.predict_property("cgcnn_bulk_modulus", nacl)
        k_si = property_models.predict_property("cgcnn_bulk_modulus", si_ase)
        self.assertGreater(k_nacl["B_GPa"], 5.0)
        self.assertGreater(k_si["B_GPa"], k_nacl["B_GPa"])

        g_nacl = property_models.predict_property("cgcnn_shear_modulus", nacl)
        g_si = property_models.predict_property("cgcnn_shear_modulus", si_ase)
        self.assertGreater(g_nacl["G_GPa"], 1.0)
        self.assertGreater(g_si["G_GPa"], g_nacl["G_GPa"])

        # Poisson ratio & Fermi energy
        nu_si = property_models.predict_property("cgcnn_poisson_ratio", si_ase)
        self.assertGreater(nu_si["poisson_ratio"], 0.05)
        self.assertLess(nu_si["poisson_ratio"], 0.5)

        efmi_si = property_models.predict_property("cgcnn_efermi", si_ase)
        self.assertIsInstance(efmi_si["efermi_eV"], float)

        # Metal vs semiconductor classification
        cls_cu = property_models.predict_property("cgcnn_semi_metal", cu_struct)
        cls_nacl = property_models.predict_property("cgcnn_semi_metal", nacl)
        self.assertTrue(cls_cu["is_metal"])
        self.assertGreater(cls_cu["p_metal"], 0.8)
        self.assertFalse(cls_nacl["is_metal"])
        self.assertLess(cls_nacl["p_metal"], 0.2)

        # cgcnn_custom requires checkpoint_path, works when supplied
        with self.assertRaises(ValueError):
            property_models.predict_property("cgcnn_custom", nacl)
        custom_res = property_models.predict_property(
            "cgcnn_custom",
            nacl,
            checkpoint_path=ROOT / "models_cache" / "cgcnn" / "band-gap.pth.tar",
        )
        self.assertAlmostEqual(custom_res["property"], gap_nacl["gap_eV"], places=5)

    def test_crabnet_custom_requires_checkpoint_and_runs_inference(self):
        import crabnet
        import pandas as pd
        import torch
        from matscreen.models import property_models

        # Without checkpoint_path -> ValueError (NOT NotImplementedError)
        with self.assertRaises(ValueError):
            property_models.predict_property("crabnet_custom", "NaCl")

        sys.modules.setdefault("CrabNet", crabnet)
        from crabnet.kingcrab import CrabNet

        # Construct tiny CrabNet model and save a valid checkpoint (bypassing missing mat2vec.csv)
        orig_read_csv = pd.read_csv
        pd.read_csv = lambda fp, *a, **kw: (
            pd.DataFrame([[0.0] * 16] * 118) if str(fp).endswith("mat2vec.csv") else orig_read_csv(fp, *a, **kw)
        )
        try:
            net = CrabNet(out_dims=3, d_model=32, N=1, heads=2, compute_device="cpu")
        finally:
            pd.read_csv = orig_read_csv

        with tempfile.TemporaryDirectory(prefix="ms_crab_") as tmp:
            ckpt_p = Path(tmp) / "crabnet_test.pth"
            torch.save(
                {
                    "weights": net.state_dict(),
                    "scaler_state": {"mean": torch.tensor(1.5), "std": torch.tensor(0.5)},
                    "model_name": "test_crabnet",
                    "heads": 2,
                },
                ckpt_p,
            )
            res = property_models.predict_property("crabnet_custom", "NaCl", checkpoint_path=ckpt_p)
            self.assertEqual(res["model"], "crabnet_custom")
            self.assertEqual(res["formula"], "NaCl")
            self.assertIsInstance(res["property"], float)
            self.assertGreater(res["uncertainty"], 0.0)

    def test_thermoelectric_optical_bridges(self):
        import numpy as np
        from matscreen.bridges import thermoelectric_optical as teo

        # Missing optional packages raise clean ImportError
        with mock.patch.dict(sys.modules, {"BoltzTraP2": None, "BoltzTraP2.dft": None}):
            with self.assertRaises(ImportError):
                teo.run_boltztrap2_vasprun(".")
        with mock.patch.dict(sys.modules, {"pyprocar": None}):
            with self.assertRaises(ImportError):
                teo.load_pyprocar_bands("PROCAR")
        with mock.patch.dict(sys.modules, {"amset": None, "amset.core": None, "amset.core.run": None}):
            with self.assertRaises(ImportError):
                teo.run_amset(".")

        # Mocked full BoltzTraP2 workflow
        fake_btp = types.ModuleType("BoltzTraP2")
        fake_dft = types.ModuleType("BoltzTraP2.dft")
        fake_sphere = types.ModuleType("BoltzTraP2.sphere")
        fake_fite = types.ModuleType("BoltzTraP2.fite")
        fake_bandlib = types.ModuleType("BoltzTraP2.bandlib")

        class FakeDFTData:
            def __init__(self, path):
                self.atoms = object()
                self.magmom = None
                self.kpoints = np.zeros((10, 3))
                self.dosweight = 2.0
                self.fermi = 0.25

            def get_lattvec(self):
                return np.eye(3)

            def get_volume(self):
                return 40.0

        fake_dft.DFTData = FakeDFTData
        fake_sphere.get_equivalences = lambda atoms, magmom, npts: ["eq"]
        fake_fite.fitde3D = lambda data, eq: "coeffs"
        fake_fite.getBTPbands = lambda eq, coeffs, lv: (np.zeros((2, 4)), np.zeros((2, 4, 3)), None)
        fake_bandlib.BTPDOS = lambda eb, vvb: (np.linspace(-1, 1, 5), np.ones(5), np.ones((5, 3, 3)), None)
        fake_bandlib.fermiintegrals = lambda eps, dos, vvdos, mur, Tr, dosweight: (
            np.ones((len(Tr), len(mur))),
            np.ones((len(Tr), len(mur), 3, 3)),
            np.ones((len(Tr), len(mur), 3, 3)),
            np.ones((len(Tr), len(mur), 3, 3)),
            None,
        )
        fake_bandlib.calc_Onsager_coefficients = lambda l0, l1, l2, mur, Tr, vol: (
            np.full((len(Tr), len(mur), 3, 3), 1e5),
            np.full((len(Tr), len(mur), 3, 3), -1.5e-4),
            np.full((len(Tr), len(mur), 3, 3), 2.5),
            None,
        )
        fake_btp.dft = fake_dft
        fake_btp.sphere = fake_sphere
        fake_btp.fite = fake_fite
        fake_btp.bandlib = fake_bandlib

        with mock.patch.dict(
            sys.modules,
            {
                "BoltzTraP2": fake_btp,
                "BoltzTraP2.dft": fake_dft,
                "BoltzTraP2.sphere": fake_sphere,
                "BoltzTraP2.fite": fake_fite,
                "BoltzTraP2.bandlib": fake_bandlib,
            },
        ):
            btp_res = teo.run_boltztrap2_vasprun("vasp_dir", temperatures=[300.0, 500.0])
            self.assertTrue(btp_res["loaded"])
            self.assertEqual(btp_res["temperatures_K"], [300.0, 500.0])
            self.assertAlmostEqual(btp_res["seebeck_uV_K"][0], -150.0, places=3)
            self.assertAlmostEqual(btp_res["sigma_over_tau"][0], 1e5, places=1)
            self.assertAlmostEqual(btp_res["kappa_e_over_tau"][0], 2.5, places=3)

        # Mocked pyprocar.io.Parser
        fake_pyprocar = types.ModuleType("pyprocar")
        fake_pyprocar.__version__ = "6.3.0"
        fake_io = types.ModuleType("pyprocar.io")

        class FakeParser:
            def __init__(self, code="vasp", dirpath="."):
                self.ebs = types.SimpleNamespace(
                    nkpoints=25,
                    nbands=16,
                    nspins=2,
                    efermi=4.12,
                    bands=np.linspace(-5.0, 8.0, 25 * 16 * 2).reshape(25, 16, 2),
                )

        fake_io.Parser = FakeParser
        fake_pyprocar.io = fake_io
        with mock.patch.dict(sys.modules, {"pyprocar": fake_pyprocar, "pyprocar.io": fake_io}):
            procar_res = teo.load_pyprocar_bands("PROCAR")
            self.assertEqual(procar_res["nkpoints"], 25)
            self.assertEqual(procar_res["nbands"], 16)
            self.assertEqual(procar_res["nspin"], 2)
            self.assertAlmostEqual(procar_res["efermi_eV"], 4.12, places=3)
            self.assertIn("energy_min_eV", procar_res["summary"])

        # Mocked amset.core.run.Runner.from_vasp
        fake_amset = types.ModuleType("amset")
        fake_core = types.ModuleType("amset.core")
        fake_run = types.ModuleType("amset.core.run")

        class FakeRunner:
            @classmethod
            def from_vasp(cls, vasprun_file, settings=None):
                return cls()

            def run(self):
                return types.SimpleNamespace(
                    temperatures=np.array([300.0]),
                    doping=np.array([-1e18, 1e18]),
                    mobility={"overall": np.array([[120.0], [95.0]])},
                    seebeck=np.array([[-140.0], [130.0]]),
                    conductivity=np.array([[2000.0], [1800.0]]),
                    electronic_thermal_conductivity=np.array([[1.2], [1.1]]),
                )

        fake_run.Runner = FakeRunner
        fake_core.run = fake_run
        fake_amset.core = fake_core
        with mock.patch.dict(
            sys.modules,
            {"amset": fake_amset, "amset.core": fake_core, "amset.core.run": fake_run},
        ):
            with tempfile.TemporaryDirectory(prefix="ms_amset_") as tmp:
                settings_p = teo.write_amset_settings(tmp)
                am_res = teo.run_amset(tmp, settings_path=settings_p)
                self.assertEqual(am_res["temperatures"], [300.0])
                self.assertEqual(am_res["doping"], [-1e18, 1e18])
                self.assertIsNotNone(am_res["seebeck"])
                self.assertIsNotNone(am_res["conductivity"])


if __name__ == "__main__":
    unittest.main()
