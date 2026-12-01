"""Integration tests verifying newly installed scientific add-ons and U-value consistency."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

from ase import Atoms
from ase.io import read

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STRUCTS = ROOT / "examples" / "structures"
TM_3D_OXIDE_ELEMENTS = ("Cu", "Fe", "Co", "Ni", "Mn", "V")


class TestInstalledAddons(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from matscreen.models.mace import load_calc

        cls.calc_cpu = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.out_dir = Path(cls.tmpdir.name) / "phonons_out"
        cls.out_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def test_addon_versions_and_cuda_cueq(self) -> None:
        import cuequivariance_torch
        import phonopy
        import seekpath
        import torch
        import torch_dftd
        from matscreen.mlip import has_cuequivariance

        self.assertGreaterEqual(
            tuple(int(x) for x in phonopy.__version__.split(".")[:2]),
            (4, 11),
            phonopy.__version__,
        )
        self.assertEqual(seekpath.__version__, "2.2.2")
        self.assertEqual(torch_dftd.__version__, "0.5.3")
        self.assertTrue(torch.__version__.startswith("2.11.0+cu128"), torch.__version__)
        self.assertTrue(torch.cuda.is_available())
        self.assertEqual(cuequivariance_torch.__version__, "0.14.0")
        self.assertEqual(
            has_cuequivariance(),
            importlib.util.find_spec("cuequivariance_ops_torch") is not None,
        )

        # Verify CUDA PyTorch tensor execution
        x = torch.ones((4, 4), device="cuda")
        self.assertEqual(float(x.sum().item()), 16.0)

    def test_mlip_load_calc_cuda_si_diamond(self) -> None:
        from matscreen.mlip import load_calc

        si = read(str(STRUCTS / "Si_diamond.cif"))
        calc_cuda = load_calc("mace-mp-0-small", device="cuda", dtype="float32")
        si.calc = calc_cuda
        energy = float(si.get_potential_energy())
        forces = si.get_forces()
        self.assertTrue(math.isfinite(energy))
        self.assertEqual(forces.shape, (len(si), 3))

    def test_phonons_si_diamond_with_phonopy_and_seekpath(self) -> None:
        from phonopy import Phonopy
        from phonopy.structure.atoms import PhonopyAtoms
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin
        from matscreen.properties.relax import run as run_relax

        self.assertIsNotNone(importlib.util.find_spec("phonopy"))
        self.assertIsNotNone(importlib.util.find_spec("seekpath"))

        si = read(str(STRUCTS / "Si_diamond.cif"))
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=si,
            relaxed=si,
            calc=lambda mid=None: self.calc_cpu,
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

        # Verify phonopy + seekpath auto_band_structure succeeds directly without silent fallback
        relaxed = ctx.relaxed
        ph = Phonopy(
            PhonopyAtoms(
                symbols=relaxed.get_chemical_symbols(),
                cell=relaxed.get_cell()[:],
                scaled_positions=relaxed.get_scaled_positions(),
            ),
            supercell_matrix=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        )
        ph.generate_displacements(distance=0.02)
        forces = []
        for scell in ph.supercells_with_displacements:
            sc_at = Atoms(
                symbols=scell.symbols,
                cell=scell.cell,
                scaled_positions=scell.scaled_positions,
                pbc=True,
            )
            sc_at.calc = self.calc_cpu
            forces.append(sc_at.get_forces())
        ph.forces = forces
        ph.produce_force_constants()
        ph.symmetrize_force_constants()
        ph.auto_band_structure()
        bs = ph.get_band_structure_dict()
        self.assertTrue(bs.get("frequencies"))

        # Run the phonons property plugin
        plug = get_plugin("phonons")
        self.assertIsNotNone(plug)
        ctx.params = {"supercell": 1, "displacement_A": 0.02}
        out = plug.run(ctx)

        self.assertIs(out["dyn_stable"], True)
        self.assertGreater(out["min_freq_THz"], -0.15)
        self.assertGreater(out["debye_T_K"], 0.0)
        self.assertTrue(math.isfinite(out["F_vib_300K_eV_atom"]))

        dos_path = self.out_dir / "phonon_dos.dat"
        self.assertTrue(dos_path.exists())
        lines = [ln for ln in dos_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
        self.assertGreater(len(lines), 10)
        freq_str, dos_str = lines[0].split("\t")
        self.assertTrue(math.isfinite(float(freq_str)))
        self.assertTrue(math.isfinite(float(dos_str)))

    def test_dispersion_mos2_monolayer_torch_dftd(self) -> None:
        from matscreen.pipeline import PluginContext
        from matscreen.properties import dispersion

        mos2 = read(str(STRUCTS / "MoS2_monolayer.cif"))
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=mos2,
            relaxed=mos2,
            calc=lambda mid=None: None,
            cfg={},
            params={"rcut_A": 12.0},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
        )
        ctx.row = {"dimensionality": "2D"}

        out = dispersion.run(ctx)
        self.assertEqual(out["disp_method"], "torch-dftd3 (PBE-D3BJ)")
        self.assertLess(out["E_disp_eV_atom"], 0.0)
        self.assertLess(out["E_disp_total_eV"], 0.0)
        self.assertTrue(out["vdw_significant"])
        self.assertEqual(warnings, [])

    def test_hubbard_u_and_vasp_out_consistency(self) -> None:
        from matscreen.bridges import vasp_out
        from matscreen.pipeline import PluginContext
        from matscreen.properties import hubbard_u

        for el in TM_3D_OXIDE_ELEMENTS:
            self.assertIn(el, hubbard_u._MP_OXIDE_U_EV)
            self.assertIn(el, vasp_out._MP_LDAU_U)
            self.assertAlmostEqual(
                hubbard_u._MP_OXIDE_U_EV[el],
                vasp_out._MP_LDAU_U[el],
                places=6,
                msg=f"Hubbard U mismatch for {el}",
            )

            oxide = Atoms(
                symbols=[el, "O"],
                positions=[[0.0, 0.0, 0.0], [2.1, 0.0, 0.0]],
                cell=[4.2, 4.2, 4.2],
                pbc=True,
            )
            ctx = PluginContext(
                atoms=oxide,
                relaxed=oxide,
                calc=lambda mid=None: None,
                cfg={},
                params={},
                progress=lambda frac, stage="": None,
                log=lambda *a, **kw: None,
                control=None,
                out_dir=None,
                warnings=[],
            )
            u_res = hubbard_u.run(ctx)
            self.assertTrue(u_res["hubbard_U_needed"])
            u_map = json.loads(u_res["hubbard_U_eV"])
            self.assertIn(el, u_map)

            with tempfile.TemporaryDirectory() as tmp:
                files = vasp_out.write_vasp_inputs(oxide, tmp, task="relax")
                incar = files["INCAR"].read_text(encoding="utf-8")
                species_sorted = sorted([el, "O"])
                expected_ldauu = " ".join(f"{u_map[s]:g}" if s == el else "0" for s in species_sorted)
                self.assertIn("LDAU = .TRUE.", incar)
                self.assertIn(f"LDAUU = {expected_ldauu}", incar)


if __name__ == "__main__":
    unittest.main()
