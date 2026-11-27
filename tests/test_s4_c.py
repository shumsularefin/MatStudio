"""Unit tests for WP S4-C: matscreen/projects.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from matscreen.projects import ProjectStore, compare_materials, compare_runs


class TestProjectsStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store_path = Path(self._tmp.name) / "projects.json"
        self.store = ProjectStore(self.store_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_project_crud_and_attachments(self) -> None:
        proj = self.store.create_project("Perovskite Oxides", "NdCuO₃ & LaNiO₃ screening")
        pid = proj["id"]
        self.assertEqual(proj["name"], "Perovskite Oxides")
        self.assertEqual(len(self.store.list_projects()), 1)

        self.store.update_project(pid, name="Solar Perovskites", description="Updated desc")
        loaded = self.store.get_project(pid)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["name"], "Solar Perovskites")
        self.assertEqual(loaded["description"], "Updated desc")

        self.store.add_run_to_project(pid, "/runs/run_01", label="Small tier")
        self.store.add_material_to_project(pid, "NdCuO3_Pnma")
        loaded = self.store.get_project(pid)
        self.assertEqual(len(loaded["runs"]), 1)
        self.assertEqual(loaded["materials"], ["NdCuO3_Pnma"])

        self.store.remove_run_from_project(pid, "/runs/run_01")
        self.store.remove_material_from_project(pid, "NdCuO3_Pnma")
        loaded = self.store.get_project(pid)
        self.assertEqual(loaded["runs"], [])
        self.assertEqual(loaded["materials"], [])

        self.assertTrue(self.store.delete_project(pid))
        self.assertFalse(self.store.delete_project(pid))
        self.assertIsNone(self.store.get_project(pid))

    def test_tags_notes_favourites_and_persistence(self) -> None:
        key = "SrTiO3_Pm3m"
        self.assertEqual(self.store.add_tag(key, "oxide"), ["oxide"])
        self.assertEqual(self.store.add_tag(key, "oxide"), ["oxide"])
        self.assertEqual(self.store.add_tag(key, "photocatalyst"), ["oxide", "photocatalyst"])
        self.assertEqual(self.store.find_by_tag("oxide"), [key])

        self.store.set_note(key, "Checked hull ≈ 0 eV/atom; lattice 3.905 Å")
        self.assertTrue(self.store.toggle_favourite(key))
        self.assertTrue(self.store.is_favourite(key))
        self.assertEqual(self.store.list_favourites(), [key])

        # Reload from disk in a fresh ProjectStore instance (UTF-8 round-trip)
        reloaded = ProjectStore(self.store_path)
        self.assertEqual(reloaded.get_tags(key), ["oxide", "photocatalyst"])
        self.assertIn("3.905 Å", reloaded.get_note(key))
        self.assertTrue(reloaded.is_favourite(key))

        self.assertEqual(reloaded.remove_tag(key, "oxide"), ["photocatalyst"])
        self.assertFalse(reloaded.set_favourite(key, False))
        reloaded.set_note(key, "")
        self.assertEqual(reloaded.set_tags(key, []), [])
        self.assertEqual(reloaded.export_state()["materials"], {})

    def test_compare_materials(self) -> None:
        rows = [
            {"name": "SrTiO3", "formula": "SrTiO3", "e_class": "Insulator", "gap_eV": 3.2, "B_GPa": 179.0},
            {"name": "NdCuO3", "formula": "NdCuO3", "e_class": "Metal", "gap_eV": 0.0, "B_GPa": 145.0},
            {"name": "BaTiO3", "formula": "BaTiO3", "e_class": "Insulator", "gap_eV": 3.2, "B_GPa": None},
        ]
        cmp_res = compare_materials(rows)
        self.assertEqual(len(cmp_res["materials"]), 3)
        by_key = {p["key"]: p for p in cmp_res["properties"]}

        self.assertAlmostEqual(by_key["gap_eV"]["min"], 0.0)
        self.assertAlmostEqual(by_key["gap_eV"]["max"], 3.2)
        self.assertAlmostEqual(by_key["gap_eV"]["spread"], 3.2)
        self.assertFalse(by_key["gap_eV"]["same"])

        self.assertAlmostEqual(by_key["B_GPa"]["min"], 145.0)
        self.assertAlmostEqual(by_key["B_GPa"]["max"], 179.0)
        self.assertEqual(by_key["B_GPa"]["values"], [179.0, 145.0, None])

    def test_compare_runs_from_files(self) -> None:
        run_a_dir = Path(self._tmp.name) / "run_a"
        run_b_dir = Path(self._tmp.name) / "run_b"
        run_a_dir.mkdir()
        run_b_dir.mkdir()

        (run_a_dir / "results.json").write_text(
            json.dumps({
                "rows": [
                    {"name": "SrTiO3", "formula": "SrTiO3", "e_class": "Insulator", "gap_eV": 3.1, "scores": {"solar": {"score": 40}}},
                    {"name": "OldMat", "formula": "NaCl", "e_class": "Insulator", "gap_eV": 8.5},
                ]
            }),
            encoding="utf-8",
        )
        (run_b_dir / "results.json").write_text(
            json.dumps({
                "rows": [
                    {"name": "SrTiO3", "formula": "SrTiO3", "e_class": "Insulator", "gap_eV": 3.25, "scores": {"solar": {"score": 45}}},
                    {"name": "NewMat", "formula": "CsPbI3", "e_class": "Semiconductor", "gap_eV": 1.7},
                ]
            }),
            encoding="utf-8",
        )

        diff = compare_runs(run_a_dir, run_b_dir)
        self.assertEqual(diff["common"], ["SrTiO3"])
        self.assertEqual(diff["only_in_a"], ["OldMat"])
        self.assertEqual(diff["only_in_b"], ["NewMat"])
        self.assertEqual(diff["summary"]["changed"], 1)

        sr = diff["diffs"][0]
        self.assertAlmostEqual(sr["changes"]["gap_eV"]["delta"], 0.15)
        self.assertAlmostEqual(sr["changes"]["score:solar"]["delta"], 5.0)

    def test_import_safety_no_numpy_or_torch(self) -> None:
        code = (
            "import sys, matscreen.projects; "
            "bad = [m for m in ('numpy', 'torch') if m in sys.modules]; "
            "assert not bad, f'Heavy modules imported: {bad}'"
        )
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
