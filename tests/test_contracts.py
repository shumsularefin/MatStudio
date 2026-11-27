"""Unit tests for Stage 0 contracts (§2.1–2.3), registries, and split worker modules."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


class TestStage0Contracts(unittest.TestCase):
    def test_import_safety(self):
        """GUI and pure registries/worker split must not import heavy ML libs at import time."""
        for mod in (
            "matscreen.app",
            "matscreen.catalog",
            "matscreen.properties",
            "matscreen.models",
            "matscreen.sources",
            "matscreen.progress",
            "matscreen.export",
            "matscreen.pipeline",
            "matscreen.worker",
        ):
            code = (
                f"import sys; import {mod}; "
                "bad = [m for m in ('numpy', 'torch', 'mace', 'ase', 'pymatgen', 'sklearn') if m in sys.modules]; "
                f"assert not bad, f'{mod} imported forbidden modules: {{bad}}'"
            )
            res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_worker_split_line_limits(self):
        for rel in ("matscreen/progress.py", "matscreen/export.py", "matscreen/pipeline.py", "matscreen/worker.py"):
            n_lines = len((ROOT / rel).read_text(encoding="utf-8").splitlines())
            self.assertLess(n_lines, 400, f"{rel} has {n_lines} lines (>= 400)")

    def test_property_plugin_discovery_and_order(self):
        from matscreen import catalog
        from matscreen.properties import get_plugin, list_plugins, run_order

        plugins = list_plugins()
        ids = {p["id"] for p in plugins}
        self.assertTrue({"relax", "eos", "rattle", "md"}.issubset(ids))

        required_keys = {"id", "label", "group", "needs", "after", "cost", "params", "outputs", "default_in_tiers"}
        meta_keys = ("id", "label", "group", "needs", "after", "params", "outputs", "default_in_tiers")
        for p in plugins:
            self.assertTrue(required_keys.issubset(p.keys()), f"Missing keys on {p.get('id')}")
            self.assertTrue(callable(p["cost"]))
            self.assertGreater(p["cost"](10, {}), 0)
            self.assertIsInstance(p["outputs"], dict)
            for out_k, spec in p["outputs"].items():
                self.assertEqual(len(spec), 2, f"{p['id']}.{out_k} must be (label, unit)")
                self.assertIsInstance(spec[0], str)
                self.assertIsInstance(spec[1], str)
            mod = get_plugin(p["id"])
            self.assertTrue(callable(mod.run))
            self.assertIn(p["id"], catalog.PLUGINS_META)
            for k in meta_keys:
                self.assertEqual(catalog.PLUGINS_META[p["id"]][k], p[k])

        # Pure data serializability
        json.dumps(catalog.PLUGINS_META)

        # Dependency ordering: relax must precede eos/rattle/md regardless of input order
        ordered = run_order(["md", "rattle", "eos", "relax", "eos"])
        self.assertEqual(ordered[0], "relax")
        self.assertEqual(len(ordered), 4)
        self.assertEqual(run_order(["eos", "relax"]), ["relax", "eos"])
        with self.assertRaises(KeyError):
            get_plugin("nonexistent_plugin")
        with self.assertRaises(KeyError):
            run_order(["relax", "nonexistent_plugin"])

    def test_property_plugins_execution_tiny_si(self):
        from ase.io import read
        from matscreen.models import load_calc
        from matscreen.pipeline import PluginContext
        from matscreen.properties import get_plugin

        atoms = read(str(ROOT / "examples" / "structures" / "Si_diamond.cif"))
        self.assertLessEqual(len(atoms), 20)

        with tempfile.TemporaryDirectory(prefix="ms_plug_") as tmp:
            out_dir = Path(tmp)
            warnings: list[str] = []
            ctx = PluginContext(
                atoms=atoms,
                relaxed=atoms,
                calc=lambda mid=None: load_calc(mid or "mace-mp-0-small", device="cpu", dtype="float32"),
                cfg={"models": ["mace-mp-0-small"], "device": "cpu", "dtype": "float32", "fmax": 0.05, "steps": 15},
                params={"fmax": 0.05, "steps": 15, "eos_points": 5, "eos_strain": 0.04, "md_steps": 10, "md_T": 300},
                progress=lambda frac, stage: None,
                log=lambda *a: None,
                control=None,
                out_dir=out_dir,
                warnings=warnings,
                model_id="mace-mp-0-small",
                model_index=0,
                name="Si_diamond.cif",
            )
            for pid in ("relax", "eos", "rattle", "md"):
                plug = get_plugin(pid)
                res = plug.run(ctx)
                self.assertTrue(res, f"{pid} returned empty result")
                for k in res:
                    self.assertIn(k, plug.PLUGIN["outputs"], f"{pid} returned undocumented key {k}")
                if pid == "relax":
                    self.assertIn("cif", res)
                    self.assertTrue((out_dir / res["cif"]).exists())
                elif pid == "eos":
                    self.assertIsNotNone(res["B_GPa"])
                    self.assertGreater(res["B_GPa"], 20.0)
                elif pid == "rattle":
                    self.assertIsInstance(res["rattle_stable"], bool)
                elif pid == "md":
                    self.assertEqual(res["md_steps"], 10)
                    self.assertIsInstance(res["md_stable"], bool)

    def test_model_backend_discovery_and_capabilities(self):
        from matscreen.catalog import MLIP_MODELS
        from matscreen.models import all_models, backend_for_model, capabilities, get_backend, list_backends, load_calc

        backends = list_backends()
        self.assertTrue(any(b["id"] == "mace" for b in backends))
        mace_mod = get_backend("mace")
        self.assertEqual(mace_mod.BACKEND["engine"], "default")
        self.assertEqual(backend_for_model("mace-mp-0-small").BACKEND["id"], "mace")

        merged = all_models()
        for k in MLIP_MODELS:
            self.assertIn(k, merged)
            self.assertEqual(merged[k]["backend"], "mace")

        caps = capabilities("mace-mp-0-small")
        self.assertIsInstance(caps, set)
        self.assertEqual(caps, {"energy", "forces", "stress"})
        calc = load_calc("mace-mp-0-small", device="cpu", dtype="float32")
        self.assertIsNotNone(calc)

        with self.assertRaises(KeyError):
            get_backend("unknown_backend")
        with self.assertRaises(KeyError):
            capabilities("unknown_model")

    def test_source_discovery_and_local_source(self):
        from matscreen.sources import get_source, list_sources

        srcs = list_sources()
        self.assertTrue(any(s["id"] == "local" for s in srcs))
        local = get_source("local")

        hits = local.search({"input_path": str(ROOT / "examples" / "structures")})
        self.assertEqual(len(hits), 7)
        for h in hits:
            self.assertTrue({"id", "formula", "natoms", "meta"}.issubset(h.keys()))
            self.assertGreater(h["natoms"], 0)

        fetched = local.fetch([hits[0]["id"], hits[1]["id"]])
        self.assertEqual(len(fetched), 2)
        for name, at in fetched:
            self.assertIsInstance(name, str)
            self.assertGreater(len(at), 0)

        fhits = local.search({"source": "formulas", "formula_text": "SrTiO3 CaTiO3"})
        self.assertEqual([h["formula"] for h in fhits], ["SrTiO3", "CaTiO3"])
        self.assertIsNone(fhits[0]["natoms"])

        ghits = local.search({"source": "generator", "template": "{A}{B}O3", "sites": {"A": "Sr", "B": "Ti"}})
        self.assertEqual(len(ghits), 1)
        self.assertEqual(ghits[0]["formula"], "SrTiO3")

        with self.assertRaises(KeyError):
            get_source("nonexistent_source")

    def test_progress_export_and_cli_scan_doctor(self):
        from matscreen.export import _csv_row, _slim, finalize
        from matscreen.progress import Control, Progress, RunLog, fmt_s

        self.assertEqual(fmt_s(45), "45 s")
        self.assertEqual(fmt_s(125), "2 min 05 s")
        self.assertEqual(fmt_s(3665), "1 h 01 min")

        events: list[dict] = []

        def cap_emit(kind, **kw):
            events.append({"type": kind, **kw})

        with tempfile.TemporaryDirectory(prefix="ms_exp_") as tmp:
            run_dir = Path(tmp)
            log = RunLog(run_dir, emit_fn=cap_emit)
            ctrl = Control(run_dir, emit_fn=cap_emit)
            prog = Progress([2.0], control=ctrl, emit_fn=cap_emit)
            prog.start_item(0)
            prog.stage(0.5, "relax", force=True)
            prog.finish_item()
            row = {
                "name": "SrTiO3.cif", "formula": "SrTiO3", "reduced_formula": "SrTiO3",
                "status": "ok", "score": 88.0, "e_class": "Insulator", "gap_eV": 3.2,
                "warnings": ["check me"], "scores": {"classify": {"score": 88.0, "why": []}},
                "mlip": {"mace-mp-0-small": {"E_atom": -7.5, "eos_points": [[1.0, -2.0]]}},
            }
            slim = _slim(row)
            self.assertNotIn("eos_points", slim["mlip"]["mace-mp-0-small"])
            self.assertIn("score_classify", _csv_row(row))
            finalize(run_dir, {"applications": ["classify"], "tier": "small"}, [row], "completed", log, emit_fn=cap_emit)
            log.close()
            self.assertTrue((run_dir / "results.csv").exists())
            self.assertTrue((run_dir / "results.json").exists())
            self.assertTrue((run_dir / "report.html").exists())
            self.assertEqual(events[-1]["type"], "done")

            cfg_p = run_dir / "scan_cfg.json"
            cfg_p.write_text(json.dumps({"source": "structures", "input_path": str(ROOT / "examples" / "structures")}),
                             encoding="utf-8")
            sc = subprocess.run([sys.executable, "-X", "utf8", "-m", "matscreen.worker", "scan", str(cfg_p)],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(sc.returncode, 0, sc.stderr)
            sc_data = json.loads(sc.stdout)
            self.assertTrue(sc_data["ok"])
            self.assertEqual(sc_data["n"], 7)

        doc = subprocess.run([sys.executable, "-X", "utf8", "-m", "matscreen.worker", "doctor"],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(doc.returncode, 0, doc.stderr)
        doc_data = json.loads(doc.stdout)
        self.assertTrue({"relax", "eos", "rattle", "md"}.issubset(doc_data["plugins"]))
        self.assertIn("local", doc_data["sources"])
        self.assertIn("mace-mp-0-small", doc_data["models"])


if __name__ == "__main__":
    unittest.main()
