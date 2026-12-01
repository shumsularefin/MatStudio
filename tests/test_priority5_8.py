"""Tests for Priority 5-8 bridges (phonons/thermal, thermoelectric/optical, catalysis/battery)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ase.io import read

ROOT = Path(__file__).resolve().parent.parent


class TestPriority5To8Bridges(unittest.TestCase):
    def test_phonon_thermal_bridge_outputs(self):
        from matscreen.bridges import phonon_thermal

        si = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        with tempfile.TemporaryDirectory() as tmp:
            p1 = phonon_thermal.export_phonopy_conf(si, tmp)
            p2 = phonon_thermal.export_alamode_in(si, tmp)
            self.assertIn("BAND = AUTO", p1.read_text(encoding="utf-8"))
            self.assertIn("&general", p2.read_text(encoding="utf-8"))
        with self.assertRaises((ImportError, ValueError)):
            phonon_thermal.fit_hiphive_fcp([], si)

    def test_thermoelectric_optical_bridge_outputs(self):
        from matscreen.bridges import thermoelectric_optical as teo

        si = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        with tempfile.TemporaryDirectory() as tmp:
            w = teo.write_wannier90_win(si, tmp)
            y = teo.write_yambo_gw_bse_input(tmp)
            bgw = teo.write_berkeleygw_inputs(tmp)
            am = teo.write_amset_settings(tmp)
            self.assertIn("begin unit_cell_cart", w.read_text(encoding="utf-8"))
            self.assertIn("BSEmod", y.read_text(encoding="utf-8"))
            self.assertIn("epsilon_cutoff", bgw["epsilon"].read_text(encoding="utf-8"))
            self.assertIn("scattering_type", am.read_text(encoding="utf-8"))
        with self.assertRaises(ImportError):
            teo.run_boltztrap2_vasprun(".")
        with self.assertRaises(ImportError):
            teo.load_pyprocar_bands("PROCAR")

    def test_catalysis_battery_bridge(self):
        from matscreen.bridges import catalysis_battery as cb

        cu = read(str(ROOT / "examples" / "structures" / "Cu_fcc.cif"))
        res = cb.enumerate_adsorption_sites(cu, miller=(1, 1, 1))
        self.assertGreater(res["n_slabs"], 0)
        self.assertGreater(res["n_sites"], 0)
        incar = cb.export_vtst_neb_incar(images=5)
        self.assertIn("LCLIMB = .TRUE.", incar)
        with self.assertRaises(ImportError):
            cb.load_ocp_calc()


if __name__ == "__main__":
    unittest.main()
