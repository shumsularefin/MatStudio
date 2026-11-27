"""Unit tests for matscreen.pool (WP S6-B)."""

from __future__ import annotations

import builtins
import time
import types
import unittest
from unittest.mock import patch

from matscreen.pool import auto_tune_pool, run_parallel


def _square(x: int) -> int:
    return x * x


class TestAutoTunePool(unittest.TestCase):
    def test_bounds_and_no_oversubscription(self) -> None:
        with patch("matscreen.pool.os.cpu_count", return_value=8), patch(
            "matscreen.pool._available_ram_gb", return_value=16.0
        ):
            n_workers, threads = auto_tune_pool(20)
            self.assertGreaterEqual(n_workers, 1)
            self.assertGreaterEqual(threads, 1)
            self.assertLessEqual(n_workers * threads, 8)
            self.assertEqual(n_workers, 8)
            self.assertEqual(threads, 1)

    def test_ram_cap_limits_workers(self) -> None:
        # 4.5 GiB available at 1.5 GiB/worker -> max 3 workers; 12 cores -> 4 threads/worker
        with patch("matscreen.pool.os.cpu_count", return_value=12), patch(
            "matscreen.pool._available_ram_gb", return_value=4.5
        ):
            n_workers, threads = auto_tune_pool(50)
            self.assertEqual(n_workers, 3)
            self.assertEqual(threads, 4)
            self.assertLessEqual(n_workers * threads, 12)

    def test_low_ram_floors_at_one_worker(self) -> None:
        with patch("matscreen.pool.os.cpu_count", return_value=4), patch(
            "matscreen.pool._available_ram_gb", return_value=0.5
        ):
            n_workers, threads = auto_tune_pool(10)
            self.assertEqual(n_workers, 1)
            self.assertEqual(threads, 4)

    def test_item_count_and_max_workers_caps(self) -> None:
        with patch("matscreen.pool.os.cpu_count", return_value=16), patch(
            "matscreen.pool._available_ram_gb", return_value=64.0
        ):
            n_workers, threads = auto_tune_pool(3)
            self.assertEqual(n_workers, 3)
            self.assertEqual(threads, 5)

            n_workers_capped, threads_capped = auto_tune_pool(100, max_workers=2)
            self.assertEqual(n_workers_capped, 2)
            self.assertEqual(threads_capped, 8)

            n_zero, t_zero = auto_tune_pool(0)
            self.assertEqual(n_zero, 1)
            self.assertGreaterEqual(t_zero, 1)

    def test_psutil_missing_fallback(self) -> None:
        real_import = builtins.__import__

        def _fake_import(name: str, *args, **kwargs):
            if name == "psutil":
                raise ImportError("no psutil")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=_fake_import), patch(
            "matscreen.pool.os.cpu_count", return_value=8
        ):
            n_workers, threads = auto_tune_pool(10)
            # Fallback is 4.0 GiB -> int(4.0 // 1.5) == 2 workers, 4 threads each
            self.assertEqual(n_workers, 2)
            self.assertEqual(threads, 4)

    def test_psutil_mocked_object(self) -> None:
        fake_psutil = types.SimpleNamespace(
            virtual_memory=lambda: types.SimpleNamespace(available=6 * (1024 ** 3))
        )
        with patch.dict("sys.modules", {"psutil": fake_psutil}), patch(
            "matscreen.pool.os.cpu_count", return_value=8
        ):
            n_workers, threads = auto_tune_pool(10)
            self.assertEqual(n_workers, 4)
            self.assertEqual(threads, 2)


class TestRunParallel(unittest.TestCase):
    def test_empty_items(self) -> None:
        self.assertEqual(run_parallel([], _square), [])

    def test_sequential_when_n_workers_one(self) -> None:
        seen: list[tuple[int, int, int]] = []
        res = run_parallel(
            [1, 2, 3, 4],
            _square,
            n_workers=1,
            on_item=lambda idx, item, val: seen.append((idx, item, val)),
        )
        self.assertEqual(res, [1, 4, 9, 16])
        self.assertEqual(seen, [(0, 1, 1), (1, 2, 4), (2, 3, 9), (3, 4, 16)])

    def test_order_preserved_with_out_of_order_completion(self) -> None:
        def slow_reverse(x: int) -> int:
            # Larger items finish faster so completion order != input order
            time.sleep(0.01 * (5 - x))
            return x * 10

        completed: list[tuple[int, int, int]] = []
        res = run_parallel(
            [1, 2, 3, 4],
            slow_reverse,
            n_workers=4,
            on_item=lambda idx, item, val: completed.append((idx, item, val)),
        )
        self.assertEqual(res, [10, 20, 30, 40])
        self.assertEqual(len(completed), 4)
        self.assertEqual(sorted(completed), [(0, 1, 10), (1, 2, 20), (2, 3, 30), (3, 4, 40)])

    def test_process_pool_execution(self) -> None:
        res = run_parallel([2, 3, 4], _square, n_workers=2, use_processes=True)
        self.assertEqual(res, [4, 9, 16])

    def test_error_handling_raises_by_default(self) -> None:
        def boom(x: int) -> int:
            if x == 2:
                raise ValueError("bad item 2")
            return x

        with self.assertRaisesRegex(ValueError, "bad item 2"):
            run_parallel([1, 2, 3], boom, n_workers=2)

        with self.assertRaisesRegex(ValueError, "bad item 2"):
            run_parallel([1, 2, 3], boom, n_workers=1)

    def test_error_handling_non_raising_mode(self) -> None:
        def boom(x: int) -> int:
            if x == 2:
                raise RuntimeError("boom")
            return x * 2

        res = run_parallel([1, 2, 3], boom, n_workers=2, raise_on_error=False)
        self.assertEqual(res, [2, None, 6])


if __name__ == "__main__":
    unittest.main()
