"""Auto-tuned parallel worker pool for MatScreen Studio."""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterable

_DEFAULT_RAM_GB = 4.0
_RAM_PER_WORKER_GB = 1.5


def _available_ram_gb() -> float:
    """Return available system RAM in GiB, or a safe fallback if psutil fails."""
    try:
        import psutil

        avail_bytes = psutil.virtual_memory().available
        if avail_bytes and avail_bytes > 0:
            return float(avail_bytes) / (1024 ** 3)
    except Exception:
        pass
    return _DEFAULT_RAM_GB


def auto_tune_pool(
    n_items: int,
    max_workers: int | None = None,
    ram_per_worker_gb: float = _RAM_PER_WORKER_GB,
) -> tuple[int, int]:
    """Choose ``(n_workers, threads_per_worker)`` without oversubscribing RAM or CPU.

    Parameters
    ----------
    n_items:
        Number of work items to process.
    max_workers:
        Optional hard upper bound on worker count.
    ram_per_worker_gb:
        Estimated RAM budget per worker in GiB (default ~1.5 GiB).

    Returns
    -------
    tuple[int, int]
        ``(n_workers, threads_per_worker)``, each guaranteed ``>= 1`` and
        satisfying ``n_workers * threads_per_worker <= cpu_count``.
    """
    cpu_count = max(1, os.cpu_count() or 1)
    avail_gb = _available_ram_gb()
    per_worker_gb = max(0.1, float(ram_per_worker_gb))

    ram_limit = max(1, int(avail_gb // per_worker_gb))
    item_limit = max(1, int(n_items))

    n_workers = min(cpu_count, ram_limit, item_limit)
    if max_workers is not None:
        n_workers = min(n_workers, max(1, int(max_workers)))
    n_workers = max(1, n_workers)

    threads_per_worker = max(1, cpu_count // n_workers)
    return n_workers, threads_per_worker


def worker_thread_env(threads_per_worker: int) -> dict[str, str]:
    """Return OpenMP/MKL thread-pinning environment variables for a worker."""
    t = str(max(1, int(threads_per_worker)))
    return {
        "OMP_NUM_THREADS": t,
        "MKL_NUM_THREADS": t,
        "OPENBLAS_NUM_THREADS": t,
        "NUMEXPR_NUM_THREADS": t,
    }


def apply_thread_limits(threads_per_worker: int) -> dict[str, str]:
    """Pin OpenMP/MKL thread counts in the current process environment."""
    env = worker_thread_env(threads_per_worker)
    os.environ.update(env)
    return env


def run_parallel(
    items: Iterable[Any],
    fn: Callable[[Any], Any],
    n_workers: int | None = None,
    on_item: Callable[[int, Any, Any], None] | None = None,
    use_processes: bool = False,
    raise_on_error: bool = True,
) -> list[Any]:
    """Run ``fn(item)`` across ``items``, preserving input order.

    Runs sequentially in-process when ``n_workers <= 1`` (or for ``<= 1`` item),
    and uses ``ProcessPoolExecutor`` or ``ThreadPoolExecutor`` when ``> 1``.
    ``on_item(idx, item, result)`` is invoked on the caller thread as each item
    finishes.
    """
    item_list = list(items)
    if not item_list:
        return []

    if n_workers is None:
        n_workers, threads_per_worker = auto_tune_pool(len(item_list))
    else:
        n_workers = max(1, int(n_workers))
        threads_per_worker = max(1, (os.cpu_count() or 1) // n_workers)
    apply_thread_limits(threads_per_worker)

    if n_workers <= 1 or len(item_list) == 1:
        results: list[Any] = []
        for idx, item in enumerate(item_list):
            try:
                res = fn(item)
            except Exception:
                if raise_on_error:
                    raise
                res = None
            results.append(res)
            if on_item is not None:
                on_item(idx, item, res)
        return results

    results = [None] * len(item_list)
    pool_kwargs: dict[str, Any] = {"max_workers": n_workers}
    if use_processes:
        executor_cls = ProcessPoolExecutor
        pool_kwargs["initializer"] = apply_thread_limits
        pool_kwargs["initargs"] = (threads_per_worker,)
    else:
        executor_cls = ThreadPoolExecutor
    with executor_cls(**pool_kwargs) as executor:
        futures = {
            executor.submit(fn, item): idx
            for idx, item in enumerate(item_list)
        }
        try:
            for fut in as_completed(futures):
                idx = futures[fut]
                try:
                    res = fut.result()
                except Exception:
                    if raise_on_error:
                        for pending in futures:
                            pending.cancel()
                        raise
                    res = None
                results[idx] = res
                if on_item is not None:
                    on_item(idx, item_list[idx], res)
        except Exception:
            for pending in futures:
                pending.cancel()
            raise

    return results
