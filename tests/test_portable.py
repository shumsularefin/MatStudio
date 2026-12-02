"""Portable edition: bundled engine/model discovery, single-engine routing, optional-model packages."""
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from matscreen import catalog

ROOT = Path(__file__).resolve().parent.parent


class PortableTests(unittest.TestCase):
    def test_model_package_map(self):
        self.assertEqual(catalog.model_package("mace-mp-0-small")[1], "mace-torch")
        self.assertEqual(catalog.model_package("sevennet-0")[1], "sevenn")
        self.assertTrue(catalog.model_package("uma-s-1")[2])      # login note shown to the user
        self.assertIsNone(catalog.model_package("no-such-model"))

    def test_bundled_mace_dir_is_searched(self):
        from matscreen import mlip

        name = catalog.MLIP_MODELS["mace-mp-0-small"]["cache"]
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "mace").mkdir()
            (Path(td) / "mace" / name).write_bytes(b"x")
            with mock.patch.dict(os.environ, {"MATSCREEN_MODELS_DIR": td}):
                self.assertEqual(mlip._bundled_model_path(name), Path(td) / "mace" / name)
                self.assertTrue(mlip.model_bundled("mace-mp-0-small"))
                self.assertFalse(mlip.model_bundled("mace-mp-0-large"))

    def test_single_engine_serves_py312_backends(self):
        from matscreen import models

        # the portable app maps "py312" to its single bundled engine, so those backends run there
        eng = {"default": sys.executable, "py312": sys.executable}
        with mock.patch.dict(os.environ, {"MATSCREEN_ENGINES": json.dumps(eng)}):
            self.assertEqual(models.engine_for("chgnet-0.3"), sys.executable)

    def test_fetch_unknown_model_reports_failure(self):
        p = subprocess.run([sys.executable, "-X", "utf8", "-m", "matscreen.worker", "fetch", "no-such-model"],
                           capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), timeout=120)
        evs = [json.loads(l[5:]) for l in p.stdout.splitlines() if l.startswith("@@EV ")]
        self.assertTrue(evs)
        self.assertEqual(evs[-1]["type"], "done")
        self.assertEqual(evs[-1]["status"], "failed")

    def test_portable_root_and_bundled_engine(self):
        import matscreen.app as app

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            rt = tdp / "runtime"                      # everything except the start file lives here
            eng = rt / "engine" / ("python.exe" if sys.platform == "win32" else "bin/python3")
            eng.parent.mkdir(parents=True)
            eng.write_bytes(b"")
            (rt / "models").mkdir()
            env = {"MATSCREEN_HOME": td, "HOME": td, "USERPROFILE": td}
            try:
                with mock.patch.dict(os.environ, env):
                    app = importlib.reload(app)
                    self.assertEqual(app.bundled_engine(), eng)
                    self.assertEqual(app.SETTINGS["engine_python"], str(eng))
                    self.assertEqual(app.SETTINGS["engines"]["py312"], str(eng))
                    e = app.engine_env()
                    self.assertEqual(e["MATSCREEN_MODELS_DIR"], str(rt / "models"))
                    self.assertEqual(json.loads(e["MATSCREEN_ENGINES"])["default"], str(eng))
            finally:
                importlib.reload(app)

    def test_device_choice_cpu_and_fallback(self):
        from matscreen import mlip

        msgs = []
        self.assertEqual(mlip.resolve_run_device("cpu", lambda *a: msgs.append(a)), "cpu")
        dev = mlip.resolve_run_device("cuda", lambda *a: msgs.append(a))
        self.assertIn(dev, ("cpu", "cuda"))           # never an unknown device name
        if dev == "cpu":                                # no GPU here: the user is told, not crashed
            self.assertTrue(any("CPU" in m[0] for m in msgs))
        self.assertIn(mlip.resolve_run_device("auto", lambda *a: None), ("cpu", "cuda", "mps"))


if __name__ == "__main__":
    unittest.main()
