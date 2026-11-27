"""Unit tests for WP S7-D: reproducibility run card, methods text, and publication export."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from matscreen.reproducibility import (
    build_run_card,
    export_pub_dat,
    export_svg_scatter,
    generate_methods_paragraph,
)

ROOT = Path(__file__).resolve().parent.parent


class TestReproducibility(unittest.TestCase):
    def test_no_heavy_imports_at_module_load(self):
        code = (
            "import sys; import matscreen.reproducibility as r; "
            "heavy = ('torch', 'ase', 'pymatgen', 'mace'); "
            "bad = [m for m in heavy if m in sys.modules]; "
            "assert not bad, f'heavy modules imported: {bad}'"
        )
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_build_run_card_writes_json_and_captures_metadata(self):
        cfg_a = {
            "tier": "medium",
            "fmax": 0.02,
            "steps": 500,
            "seed": 42,
            "eos": True,
        }
        cfg_b = {
            "eos": True,
            "seed": 42,
            "steps": 500,
            "fmax": 0.02,
            "tier": "medium",
        }
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run_01"
            card = build_run_card(run_dir, cfg_a, extra={"note": "NdCuO3 test"})
            card_b = build_run_card(Path(tmp) / "run_02", cfg_b)

            card_file = run_dir / "run_card.json"
            self.assertTrue(card_file.exists())
            loaded = json.loads(card_file.read_text(encoding="utf-8"))

            self.assertEqual(loaded["config_hash"], card_b["config_hash"])
            self.assertEqual(len(loaded["config_hash"]), 64)
            self.assertIn("timestamp", loaded)
            self.assertIn("python", loaded)
            self.assertIn("os", loaded)
            for pkg in ("ase", "pymatgen", "torch", "mace"):
                self.assertIn(pkg, loaded["packages"])
            self.assertEqual(loaded["model_keys"], ["mace-mp-0-medium"])
            self.assertEqual(loaded["seeds"]["seed"], 42)
            self.assertEqual(loaded["extra"]["note"], "NdCuO3 test")
            self.assertEqual(card["config_hash"], loaded["config_hash"])

    def test_generate_methods_paragraph_mlip_and_lite(self):
        cfg = {"tier": "medium", "fmax": 0.02, "steps": 500, "eos": True, "seed": 7}
        with tempfile.TemporaryDirectory() as tmp:
            card = build_run_card(tmp, cfg)
        text = generate_methods_paragraph(cfg, card)
        self.assertIn("Medium", text)
        self.assertIn("MACE-MP-0 medium", text)
        self.assertIn("mace-mp-0-medium", text)
        self.assertIn("0.02 eV/Å", text)
        self.assertIn("500", text)
        self.assertIn("equation-of-state", text)
        self.assertIn(f"Python {card['python']}", text)
        self.assertIn("DFT", text)

        lite_cfg = {"tier": "lite"}
        with tempfile.TemporaryDirectory() as tmp:
            lite_card = build_run_card(tmp, lite_cfg)
        lite_text = generate_methods_paragraph(lite_cfg, lite_card)
        self.assertIn("Lite", lite_text)
        self.assertIn("Random Forest", lite_text)

    def test_export_pub_dat_origin_format_with_units(self):
        rows = [
            {"name": "NdCuO3", "formula": "NdCuO3", "V_atom": 12.34, "E_atom": -6.78},
            {"name": "LaCuO3", "formula": "LaCuO3", "V_atom": 12.90, "E_atom": -6.91},
            {"name": "BadRow", "formula": "X", "V_atom": None, "E_atom": -5.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = export_pub_dat(rows, Path(tmp) / "pub" / "ev_curve.dat")
            self.assertTrue(out.exists())
            lines = out.read_text(encoding="utf-8").splitlines()
            headers = [ln for ln in lines if ln.startswith("#")]
            data = [ln for ln in lines if not ln.startswith("#") and ln.strip()]

            self.assertGreaterEqual(len(headers), 3)
            header_blob = "\n".join(headers)
            self.assertIn("V_atom", header_blob)
            self.assertIn("E_atom", header_blob)
            self.assertIn("Å³/atom", header_blob)
            self.assertIn("eV/atom", header_blob)
            self.assertEqual(len(data), 2)
            self.assertIn("\t", data[0])
            self.assertIn("NdCuO3", data[0])

    def test_export_svg_scatter_valid_xml_and_edge_cases(self):
        rows = [
            {"name": "A", "V_atom": 11.5, "E_atom": -6.1},
            {"name": "B & C", "V_atom": 12.5, "E_atom": -6.5},
            {"name": "Skip", "V_atom": float("nan"), "E_atom": -6.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = export_svg_scatter(rows, "V_atom", "E_atom", Path(tmp) / "scatter.svg")
            self.assertTrue(svg_path.exists())
            content = svg_path.read_text(encoding="utf-8")
            root = ET.fromstring(content)
            self.assertTrue(root.tag.endswith("svg"))
            circles = [el for el in root.iter() if el.tag.endswith("circle")]
            self.assertEqual(len(circles), 2)
            self.assertIn("V_atom (Å³/atom)", content)
            self.assertIn("E_atom (eV/atom)", content)

            empty_svg = export_svg_scatter([], "V_atom", "E_atom", Path(tmp) / "empty.svg")
            ET.fromstring(empty_svg.read_text(encoding="utf-8"))
            self.assertIn("No valid data points", empty_svg.read_text(encoding="utf-8"))

            single_svg = export_svg_scatter(
                [{"name": "Only", "V_atom": 12.0, "E_atom": -6.2}],
                "V_atom",
                "E_atom",
                Path(tmp) / "single.svg",
            )
            single_root = ET.fromstring(single_svg.read_text(encoding="utf-8"))
            self.assertEqual(len([el for el in single_root.iter() if el.tag.endswith("circle")]), 1)


if __name__ == "__main__":
    unittest.main()
