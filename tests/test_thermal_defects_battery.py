"""Tests for upgraded Category 04/05/07 science engines: thermal (phono3py), defects (VacancyGenerator), battery (CI-NEB)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ase.io import read

from matscreen.models.mace import load_calc
from matscreen.pipeline import PluginContext
from matscreen.properties import battery, defects, thermal

ROOT = Path(__file__).resolve().parent.parent
STRUCTS = ROOT / "examples" / "structures"


def _make_layered_licoo2():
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


def _make_ctx(atoms, calc_fn, *, cfg=None, params=None, warnings=None, model_id="mace-mp-0-small", name="test"):
    return PluginContext(
        atoms=atoms,
        relaxed=atoms,
        calc=calc_fn,
        cfg=cfg or {"models": [model_id]},
        params=params or {},
        progress=lambda frac, stage="": None,
        log=lambda *a, **kw: None,
        control=None,
        out_dir=None,
        warnings=warnings if warnings is not None else [],
        model_id=model_id,
        name=name,
    )


class TestThermalDefectsBattery(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.refs_dir = Path(cls.tmpdir.name) / "refs"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def test_gui_and_plugin_import_safety(self) -> None:
        """Importing app and thermal/defects/battery modules must not load heavy libs."""
        for mod in (
            "matscreen.app",
            "matscreen.properties.thermal",
            "matscreen.properties.defects",
            "matscreen.properties.battery",
        ):
            code = (
                f"import sys; import {mod}; "
                "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'phono3py', 'phonopy', 'sklearn') "
                "if m in sys.modules]; "
                f"assert not bad, f'{mod} imported forbidden modules: {{bad}}'"
            )
            res = subprocess.run(
                [sys.executable, "-c", code],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_thermal_phono3py_bte_on_si_diamond(self) -> None:
        atoms = read(STRUCTS / "Si_diamond.cif")
        warnings: list[str] = []
        ctx = PluginContext(
            atoms=atoms,
            relaxed=atoms,
            calc=lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"]},
            params={"T_K": 300, "phono3py_bte": True},
            progress=lambda frac, stage="": None,
            log=lambda *a, **kw: None,
            control=None,
            out_dir=None,
            warnings=warnings,
            model_id="mace-mp-0-small",
            name="Si_diamond",
        )
        out = thermal.run(ctx)
        self.assertEqual(out.get("kappa_L_source"), "phono3py-BTE")
        self.assertGreater(out["kappa_L_W_mK"], 0.0)
        self.assertGreater(out["alpha_V_1e5_K"], 0.0)
        self.assertGreaterEqual(out["Cp_J_mol_K"], 10.0)
        self.assertLessEqual(out["Cp_J_mol_K"], 30.0)
        self.assertTrue(any("phono3py-BTE" in w for w in warnings))

    def test_thermal_fallbacks_disabled_large_cell_and_calc_error(self) -> None:
        si = read(STRUCTS / "Si_diamond.cif")
        # 1. Disabled via params -> Slack/Debye
        warnings: list[str] = []
        ctx = _make_ctx(
            si,
            lambda mid=None: self.calc,
            params={"T_K": 300, "phono3py_bte": False},
            warnings=warnings,
            name="Si_diamond",
        )
        ctx.row = {"B_GPa": 98.0, "G_GPa": 68.0, "gruneisen": 1.0}
        out_disabled = thermal.run(ctx)
        self.assertEqual(out_disabled.get("kappa_L_source"), "Slack/Debye")
        self.assertGreater(out_disabled["kappa_L_W_mK"], 0.0)

        # 2. Cell larger than max_bte_atoms -> _try_phono3py returns None and run falls back
        sto = read(STRUCTS / "SrTiO3_cubic.cif")
        self.assertIsNone(thermal._try_phono3py(sto, lambda mid=None: self.calc, 300.0, max_bte_atoms=4))
        ctx_sto = _make_ctx(
            sto,
            lambda mid=None: (_ for _ in ()).throw(RuntimeError("boom")),
            params={"T_K": 300},
            name="SrTiO3_cubic",
        )
        ctx_sto.row = {"B_GPa": 170.0, "gruneisen": 1.4}
        out_sto = thermal.run(ctx_sto)
        self.assertEqual(out_sto.get("kappa_L_source"), "Slack/Debye")

        # 3. Direct _try_phono3py when get_calc raises -> None
        self.assertIsNone(
            thermal._try_phono3py(si, lambda mid=None: (_ for _ in ()).throw(RuntimeError("no calc")), 300.0)
        )

    def test_defects_vacancy_generator_and_fallback(self) -> None:
        from pymatgen.core import Lattice, Structure
        from pymatgen.io.ase import AseAtomsAdaptor

        # Multi-site structure with 2 inequivalent O sites (apical & equatorial in I4/mmm)
        lat = Lattice.tetragonal(3.9, 12.6)
        la2cuo4_st = Structure.from_spacegroup(
            "I4/mmm",
            lat,
            ["La", "Cu", "O", "O"],
            [[0.0, 0.0, 0.36], [0.0, 0.0, 0.0], [0.0, 0.5, 0.0], [0.0, 0.0, 0.18]],
        )
        la2cuo4 = AseAtomsAdaptor.get_atoms(la2cuo4_st)
        sites, source = defects._enumerate_vacancy_sites(la2cuo4, ["O", "Cu", "La"])
        self.assertEqual(source, "pymatgen.analysis.defects.VacancyGenerator")
        self.assertEqual(len(sites), 4)
        self.assertEqual(sum(1 for el, _ in sites if el == "O"), 2)

        # Full defects.run on SrTiO3_cubic with VacancyGenerator
        sto = read(STRUCTS / "SrTiO3_cubic.cif")
        warnings: list[str] = []
        ctx = _make_ctx(
            sto,
            lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"], "refs_dir": str(self.refs_dir)},
            params={"supercell_min_A": 6.0, "relax_defect": 0, "steps": 5},
            warnings=warnings,
            name="SrTiO3_cubic",
        )
        out = defects.run(ctx)
        self.assertEqual(out["defect_source"], "pymatgen.analysis.defects.VacancyGenerator")
        self.assertGreaterEqual(out["n_inequivalent_vacancies"], 3)
        self.assertEqual(set(out["E_vac_by_species"].keys()), {"Sr", "Ti", "O"})
        self.assertGreater(out["O_vac_eV"], 0.0)
        self.assertLessEqual(out["min_E_vac_eV"], out["O_vac_eV"])
        self.assertGreaterEqual(out["reducibility_index"], 0.0)
        self.assertLessEqual(out["reducibility_index"], 1.0)

        # Fallback when pymatgen.analysis.defects.generators is unavailable
        with patch.dict(sys.modules, {"pymatgen.analysis.defects.generators": None}):
            out_fb = defects.run(ctx)
        self.assertEqual(out_fb["defect_source"], "species-first-site-fallback")
        self.assertEqual(out_fb["n_inequivalent_vacancies"], 3)
        self.assertEqual(set(out_fb["E_vac_by_species"].keys()), {"Sr", "Ti", "O"})

    def test_battery_ci_neb_uses_climb_true_and_outputs(self) -> None:
        import ase.mep

        atoms = _make_layered_licoo2()
        climb_flags: list[bool] = []
        orig_neb = ase.mep.NEB

        def spy_neb(*args, **kwargs):
            climb_flags.append(bool(kwargs.get("climb", False)))
            return orig_neb(*args, **kwargs)

        with patch("ase.mep.NEB", side_effect=spy_neb):
            barrier = battery._estimate_hop_barrier(
                atoms,
                ion="Li",
                calc=self.calc,
                n_images=3,
                neb_steps=5,
            )
        self.assertIn(False, climb_flags)
        self.assertIn(True, climb_flags)
        self.assertGreaterEqual(barrier, 0.0)

        warnings: list[str] = []
        ctx = _make_ctx(
            atoms,
            lambda mid=None: self.calc,
            cfg={"models": ["mace-mp-0-small"], "battery_relax_steps": 10},
            params={"working_ion": "auto", "neb_images": 3, "neb_steps": 5},
            warnings=warnings,
            name="LiCoO2",
        )
        out = battery.run(ctx)
        for key in (
            "battery_active",
            "working_ion",
            "avg_voltage_V",
            "capacity_mAh_g",
            "vol_change_pct",
            "hop_barrier_eV",
        ):
            self.assertIn(key, out)
        self.assertTrue(out["battery_active"])
        self.assertEqual(out["working_ion"], "Li")
        self.assertGreaterEqual(out["hop_barrier_eV"], 0.0)


if __name__ == "__main__":
    unittest.main()
