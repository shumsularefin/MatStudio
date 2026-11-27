"""Unit tests for WP S2-G: real-property scoring and heuristic fallbacks in applications.py."""
from __future__ import annotations

import unittest

from matscreen import applications


def _base_row(**overrides):
    row = {
        "formula": "TestMat",
        "gap_eV": 0.5,
        "p_metal": 0.2,
        "flags": {
            "elements": ["Ni", "O"],
            "toxic": [],
            "precious": [],
            "radioactive": [],
            "oer_active": ["Ni"],
            "her_active": ["Ni"],
            "has_oxide": True,
            "mobile_ions": ["Li"],
            "redox_tm": ["Co"],
            "magnetic_ions": ["Ni"],
            "mean_atomic_mass": 50.0,
        },
    }
    row.update(overrides)
    return row


class TestApplicationsS2G(unittest.TestCase):
    def test_classify_returns_none(self):
        sc, why = applications.score("classify", _base_row(), {}, {})
        self.assertIsNone(sc)
        self.assertEqual(why, [])

    def test_heuristic_fallbacks_remain_intact(self):
        row = _base_row()
        oer_sc, oer_why = applications.score("electrocatalyst_oer", row, {}, {})
        her_sc, her_why = applications.score("electrocatalyst_her", row, {}, {})
        bat_sc, bat_why = applications.score("battery_cathode", row, {}, {})
        te_sc, te_why = applications.score("thermoelectric", row, {}, {})
        mag_sc, mag_why = applications.score("magnetic", row, {}, {})

        self.assertGreater(oer_sc, 50.0)
        self.assertTrue(any("active elements" in r for r in oer_why))
        self.assertGreater(her_sc, 40.0)
        self.assertTrue(any("active elements" in r for r in her_why))
        self.assertGreater(bat_sc, 80.0)
        self.assertTrue(any("mobile ions" in r for r in bat_why))
        self.assertGreater(te_sc, 40.0)
        self.assertTrue(any("mean atomic mass" in r for r in te_why))
        self.assertEqual(mag_sc, 100.0)
        self.assertTrue(any("open-shell ions" in r for r in mag_why))

    def test_oer_real_overpotential(self):
        good = _base_row(gap_eV=0.0, p_metal=0.9, oer_overpotential_V=0.35)
        poor = _base_row(gap_eV=0.0, p_metal=0.9, oer_overpotential_V=1.35)
        sc_good, why_good = applications.score("electrocatalyst_oer", good, {}, {})
        sc_poor, _ = applications.score("electrocatalyst_oer", poor, {}, {})
        self.assertGreater(sc_good, sc_poor)
        self.assertTrue(any("OER η" in r for r in why_good))

    def test_her_real_dG_H(self):
        good = _base_row(gap_eV=0.0, p_metal=0.95, dG_H_eV=-0.10)
        poor = _base_row(gap_eV=0.0, p_metal=0.95, dG_H_eV=-1.20)
        sc_good, why_good = applications.score("electrocatalyst_her", good, {}, {})
        sc_poor, _ = applications.score("electrocatalyst_her", poor, {}, {})
        self.assertGreater(sc_good, sc_poor)
        self.assertTrue(any("ΔG_H*" in r for r in why_good))

    def test_battery_real_properties(self):
        good = _base_row(
            battery_active=True,
            avg_voltage_V=3.9,
            capacity_mAh_g=200.0,
            hop_barrier_eV=0.25,
        )
        poor = _base_row(
            battery_active=True,
            avg_voltage_V=0.9,
            capacity_mAh_g=40.0,
            hop_barrier_eV=1.2,
        )
        inactive = _base_row(
            battery_active=False,
            avg_voltage_V=3.9,
            capacity_mAh_g=200.0,
            hop_barrier_eV=0.25,
        )
        sc_good, why_good = applications.score("battery_cathode", good, {}, {})
        sc_poor, _ = applications.score("battery_cathode", poor, {}, {})
        _, why_inact = applications.score("battery_cathode", inactive, {}, {})
        self.assertGreater(sc_good, sc_poor)
        self.assertTrue(any("avg voltage" in r for r in why_good))
        self.assertTrue(any("hop barrier" in r for r in why_good))
        self.assertTrue(any("mobile ions" in r for r in why_inact))

    def test_thermoelectric_real_kappa_L(self):
        low_k = _base_row(gap_eV=0.4, p_metal=0.0, kappa_L_W_mK=1.5)
        high_k = _base_row(gap_eV=0.4, p_metal=0.0, kappa_L_W_mK=25.0)
        sc_low, why_low = applications.score("thermoelectric", low_k, {}, {})
        sc_high, _ = applications.score("thermoelectric", high_k, {}, {})
        self.assertGreater(sc_low, sc_high)
        self.assertTrue(any("κ_L" in r for r in why_low))

    def test_magnetic_real_properties(self):
        fm = _base_row(total_magmom_muB=3.0, magnetic_ground_state="ferromagnetic")
        afm = _base_row(total_magmom_muB=0.0, magnetic_ground_state="antiferromagnetic")
        nm = _base_row(total_magmom_muB=0.0, magnetic_ground_state="non-magnetic")
        sc_fm, why_fm = applications.score("magnetic", fm, {}, {})
        sc_afm, _ = applications.score("magnetic", afm, {}, {})
        sc_nm, _ = applications.score("magnetic", nm, {}, {})
        self.assertGreater(sc_fm, sc_afm)
        self.assertGreater(sc_afm, sc_nm)
        self.assertEqual(sc_nm, 0.0)
        self.assertTrue(any("magnetic moment" in r for r in why_fm))

    def test_stability_ehull_dyn_born(self):
        stable = _base_row(
            gap_eV=1.34,
            p_metal=0.0,
            E_hull_eV_atom=0.02,
            dyn_stable=True,
            born_stable=True,
        )
        unstable = _base_row(
            gap_eV=1.34,
            p_metal=0.0,
            E_hull_eV_atom=0.40,
            dyn_stable=False,
            born_stable=False,
        )
        sc_ok, why_ok = applications.score("solar", stable, {}, {})
        sc_bad, why_bad = applications.score("solar", unstable, {}, {})
        self.assertGreater(sc_ok, sc_bad)
        for text in ("E_hull", "dyn_stable", "born_stable"):
            self.assertTrue(any(text in r for r in why_ok), f"Missing {text} in why_ok")
            self.assertTrue(any(text in r for r in why_bad), f"Missing {text} in why_bad")


if __name__ == "__main__":
    unittest.main()
