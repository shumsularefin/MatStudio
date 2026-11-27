"""Unit tests for WP S5-D (matscreen.assistant) — offline, <5s."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from matscreen.applications import APPLICATIONS
from matscreen.assistant import explain_candidate, nl_to_config, summarize_run
from matscreen.catalog import FAMILIES, TIERS

ROOT = Path(__file__).resolve().parent.parent


class TestNlToConfig(unittest.TestCase):
    def test_solar_oxide_perovskite_medium(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("no network allowed")):
            cfg = nl_to_config("screen oxide perovskites for solar cells with medium tier")
        self.assertEqual(cfg["tier"], "medium")
        self.assertEqual(cfg["models"], TIERS["medium"]["models"])
        self.assertEqual(cfg["family"], "perovskite")
        self.assertIn("solar", cfg["applications"])
        self.assertIn("O", cfg.get("required_elements", []))
        self.assertIn(cfg["tier"], TIERS)
        self.assertIn(cfg["family"], FAMILIES)
        for app in cfg["applications"]:
            self.assertIn(app, APPLICATIONS)

    def test_various_apps_families_tiers(self):
        cases = [
            ("2d photocatalyst for water splitting heavy tier", "heavy", "2d", "photocatalyst_h2"),
            ("lead-free double perovskite for tandem top cell small tier", "small", "double_perovskite", "tandem"),
            ("spinel battery cathode with ensemble uncertainty", "ensemble", "spinel", "battery_cathode"),
            ("transparent conductor oxides", "lite", "auto", "tco"),
        ]
        for prompt, exp_tier, exp_fam, exp_app in cases:
            cfg = nl_to_config(prompt)
            self.assertEqual(cfg["tier"], exp_tier, prompt)
            self.assertEqual(cfg["family"], exp_fam, prompt)
            self.assertIn(exp_app, cfg["applications"], prompt)

    def test_custom_gap_and_fallback(self):
        cfg = nl_to_config("find oxides with band gap between 1.5 and 2.5 eV")
        self.assertIn("custom", cfg["applications"])
        self.assertEqual(cfg["app_params"]["custom"]["gap_min"], 1.5)
        self.assertEqual(cfg["app_params"]["custom"]["gap_max"], 2.5)
        self.assertIn("O", cfg["app_params"]["custom"]["require_any"])

        empty_cfg = nl_to_config("")
        self.assertEqual(empty_cfg["tier"], "lite")
        self.assertEqual(empty_cfg["family"], "auto")
        self.assertEqual(empty_cfg["applications"], ["classify"])

    def test_api_key_network_failure_falls_back(self):
        with patch("urllib.request.urlopen", side_effect=OSError("offline")):
            cfg = nl_to_config("solar perovskites medium tier", api_key="sk-test-offline")
        self.assertEqual(cfg["tier"], "medium")
        self.assertEqual(cfg["family"], "perovskite")
        self.assertIn("solar", cfg["applications"])


class TestExplainCandidate(unittest.TestCase):
    def test_full_candidate_explanation(self):
        row = {
            "name": "CsPbI3_cubic",
            "reduced_formula": "CsPbI3",
            "family": "perovskite",
            "gap_eV": 1.73,
            "e_class": "Semiconductor",
            "p_metal": 0.04,
            "class_confidence": 0.96,
            "E_hull_eV_atom": 0.018,
            "dyn_stable": True,
            "confidence": 0.88,
            "warnings": ["contains toxic Pb"],
            "scores": {
                "solar": {
                    "score": 54.2,
                    "why": ["gap 1.73 eV vs window 1.0-1.7 eV -> 0.91", "toxic: Pb (x0.6)"],
                }
            },
        }
        txt = explain_candidate(row, app_id="solar")
        for needle in ("CsPbI3", "1.73 eV", "semiconductor", "0.018 eV/atom", "0.88", "contains toxic Pb", "54.2/100"):
            self.assertIn(needle, txt)
        self.assertGreaterEqual(txt.count("."), 4)

    def test_partial_and_error_rows(self):
        partial = {"formula": "TiO2", "e_class": "Insulator", "stability_score": 0.91}
        txt = explain_candidate(partial, app_id="tco")
        self.assertIn("TiO2", txt)
        self.assertIn("0.91", txt)

        err_row = {"name": "bad_cif", "status": "error", "error": "ValueError: empty cell"}
        err_txt = explain_candidate(err_row)
        self.assertIn("bad_cif", err_txt)
        self.assertIn("ValueError: empty cell", err_txt)


class TestSummarizeRun(unittest.TestCase):
    def test_summarize_run_ranks_and_warnings(self):
        cfg = {"tier": "medium", "applications": ["solar"]}
        results = [
            {
                "reduced_formula": "BaTiO3",
                "status": "ok",
                "gap_eV": 3.10,
                "E_hull_eV_atom": 0.010,
                "scores": {"solar": {"score": 25.0, "why": []}},
                "warnings": [],
            },
            {
                "reduced_formula": "MAPbI3",
                "status": "ok",
                "gap_eV": 1.55,
                "E_hull_eV_atom": 0.020,
                "scores": {"solar": {"score": 82.5, "why": []}},
                "warnings": ["toxic Pb"],
            },
            {
                "name": "corrupt_1",
                "status": "error",
                "error": "bad file",
                "warnings": [],
            },
        ]
        summary = summarize_run(results, cfg)
        self.assertIn("3 candidate(s)", summary)
        self.assertIn("2 succeeded", summary)
        self.assertIn("1 failed", summary)
        self.assertIn("MAPbI3", summary)
        self.assertIn("82.5/100", summary)
        self.assertIn("toxic Pb", summary)
        self.assertLess(summary.index("MAPbI3"), summary.index("BaTiO3"))

    def test_summarize_empty(self):
        self.assertIn("No candidates", summarize_run([], {"applications": ["solar"]}))


class TestImportSafety(unittest.TestCase):
    def test_no_heavy_imports(self):
        code = (
            "import sys; import matscreen.assistant; "
            "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
            "assert not bad, f'assistant imported forbidden modules: {bad}'"
        )
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)


if __name__ == "__main__":
    unittest.main()
