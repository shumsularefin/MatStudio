"""Unit tests for WP S3-A online database sources (optimade + mp_api)."""
from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from matscreen import sources
from matscreen.sources import mp_api, optimade


class _FakeResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestSourceDiscovery(unittest.TestCase):
    def test_sources_discover_optimade_and_mp_api(self):
        listed = sources.list_sources(refresh=True)
        ids = {s["id"] for s in listed}
        self.assertIn("optimade", ids)
        self.assertIn("mp_api", ids)
        self.assertIs(sources.get_source("optimade"), optimade)
        self.assertIs(sources.get_source("mp_api"), mp_api)


class TestOptimadeSource(unittest.TestCase):
    def setUp(self):
        optimade._STRUCT_CACHE.clear()

    def test_search_and_fetch_parsing(self):
        sample_payload = {
            "data": [
                {
                    "id": "mp-149",
                    "type": "structures",
                    "attributes": {
                        "chemical_formula_reduced": "Si",
                        "chemical_formula_descriptive": "Si2",
                        "nsites": 2,
                        "nelements": 1,
                        "dimension_types": [1, 1, 1],
                        "lattice_vectors": [
                            [0.0, 2.73, 2.73],
                            [2.73, 0.0, 2.73],
                            [2.73, 2.73, 0.0],
                        ],
                        "cartesian_site_positions": [
                            [0.0, 0.0, 0.0],
                            [1.365, 1.365, 1.365],
                        ],
                        "species_at_sites": ["Si", "Si"],
                        "species": [{"name": "Si", "chemical_symbols": ["Si"]}],
                    },
                }
            ]
        }

        seen_urls: list[str] = []

        def fake_urlopen(req, timeout=None):
            seen_urls.append(req.full_url)
            return _FakeResponse(sample_payload)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            hits = optimade.search(
                {"provider": "mp", "elements": ["Si"], "nelements": 1, "limit": 5}
            )

        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "mp:mp-149")
        self.assertEqual(hits[0]["formula"], "Si")
        self.assertEqual(hits[0]["natoms"], 2)
        self.assertEqual(hits[0]["meta"]["provider"], "mp")
        self.assertIn("page_limit=5", seen_urls[0])
        self.assertIn("optimade.materialsproject.org", seen_urls[0])

        # Fetch from cache
        fetched = optimade.fetch([hits[0]["id"]])
        self.assertEqual(len(fetched), 1)
        name, atoms = fetched[0]
        self.assertEqual(name, "Si_mp-149")
        self.assertEqual(len(atoms), 2)
        self.assertEqual(atoms.get_chemical_symbols(), ["Si", "Si"])
        self.assertTrue(all(atoms.pbc))

        # Fetch uncached ID triggers GET /structures/<id>
        optimade._STRUCT_CACHE.clear()
        single_payload = {"data": sample_payload["data"][0]}
        with patch("urllib.request.urlopen", return_value=_FakeResponse(single_payload)) as mock_open:
            fetched_uncached = optimade.fetch(["mp:mp-149"])
        self.assertEqual(mock_open.call_count, 1)
        self.assertEqual(len(fetched_uncached[0][1]), 2)

    def test_offline_error_is_graceful(self):
        with patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("Name or service not known"),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                optimade.search({"provider": "oqmd", "formula": "NdCuO3"})
        self.assertIn("OPTIMADE", str(ctx.exception))


class TestMpApiSource(unittest.TestCase):
    def setUp(self):
        mp_api._STRUCT_CACHE.clear()

    def test_missing_api_key_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            with patch("pathlib.Path.home", return_value=fake_home):
                with self.assertRaises(ValueError) as ctx:
                    mp_api.search({"formula": "NdCuO3"})
        self.assertIn("mp_api_key", str(ctx.exception))

    def test_search_and_fetch_with_settings_key(self):
        sample_payload = {
            "data": [
                {
                    "material_id": "mp-12345",
                    "formula_pretty": "SrTiO3",
                    "nsites": 5,
                    "energy_above_hull": 0.0,
                    "formation_energy_per_atom": -3.15,
                    "band_gap": 1.82,
                    "symmetry": {"symbol": "Pm-3m"},
                    "structure": {
                        "lattice": {
                            "matrix": [[3.9, 0.0, 0.0], [0.0, 3.9, 0.0], [0.0, 0.0, 3.9]],
                            "pbc": [True, True, True],
                        },
                        "sites": [
                            {"species": [{"element": "Sr", "occu": 1}], "xyz": [0.0, 0.0, 0.0]},
                            {"species": [{"element": "Ti", "occu": 1}], "xyz": [1.95, 1.95, 1.95]},
                            {"species": [{"element": "O", "occu": 1}], "xyz": [1.95, 1.95, 0.0]},
                            {"species": [{"element": "O", "occu": 1}], "xyz": [1.95, 0.0, 1.95]},
                            {"species": [{"element": "O", "occu": 1}], "xyz": [0.0, 1.95, 1.95]},
                        ],
                    },
                }
            ]
        }

        seen_headers: dict[str, str] = {}

        def fake_urlopen(req, timeout=None):
            seen_headers.update({k.lower(): v for k, v in req.header_items()})
            return _FakeResponse(sample_payload)

        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            cfg_dir = fake_home / ".matscreen"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "settings.json").write_text(
                json.dumps({"mp_api_key": "test-secret-key"}),
                encoding="utf-8",
            )
            with patch("pathlib.Path.home", return_value=fake_home), patch(
                "urllib.request.urlopen", side_effect=fake_urlopen
            ):
                hits = mp_api.search({"formula": "SrTiO3", "limit": 5})
                self.assertEqual(seen_headers.get("x-api-key"), "test-secret-key")
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0]["id"], "mp-12345")
                self.assertEqual(hits[0]["formula"], "SrTiO3")
                self.assertEqual(hits[0]["natoms"], 5)
                self.assertEqual(hits[0]["meta"]["spacegroup"], "Pm-3m")

                fetched = mp_api.fetch(["mp-12345"])
                self.assertEqual(len(fetched), 1)
                name, atoms = fetched[0]
                self.assertEqual(name, "SrTiO3_mp-12345")
                self.assertEqual(len(atoms), 5)
                self.assertEqual(atoms.get_chemical_symbols(), ["Sr", "Ti", "O", "O", "O"])

                # Uncached fetch triggers HTTP call with settings key
                mp_api._STRUCT_CACHE.clear()
                fetched2 = mp_api.fetch(["mp-12345"])
                self.assertEqual(len(fetched2[0][1]), 5)


if __name__ == "__main__":
    unittest.main()
