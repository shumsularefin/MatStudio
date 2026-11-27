"""Crash-safe screening cache and ordered run queue (stdlib-only, UTF-8)."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any


def _item_digest_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Extract deterministic identity/structure fields for an input item."""
    payload: dict[str, Any] = {
        "kind": item.get("kind", ""),
        "formula": item.get("formula", ""),
        "name": item.get("name", ""),
    }
    raw_bytes = item.get("bytes")
    if isinstance(raw_bytes, (bytes, bytearray)):
        payload["bytes_sha256"] = hashlib.sha256(bytes(raw_bytes)).hexdigest()
    elif isinstance(raw_bytes, str):
        payload["bytes_sha256"] = hashlib.sha256(raw_bytes.encode("utf-8")).hexdigest()

    for text_key in ("cif", "structure", "poscar", "xyz", "text"):
        val = item.get(text_key)
        if isinstance(val, str) and val:
            payload[f"{text_key}_sha256"] = hashlib.sha256(val.encode("utf-8")).hexdigest()

    path_val = item.get("path")
    if path_val:
        p = Path(path_val)
        if p.is_file():
            payload["file_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
        else:
            payload["path"] = str(path_val)
    return payload


def _cfg_digest_payload(cfg: dict[str, Any]) -> dict[str, Any]:
    """Extract sorted models, plugins, and key screening parameters from cfg."""
    models = sorted(str(m) for m in (cfg.get("models") or []))
    plugins = sorted(str(p) for p in (cfg.get("plugins") or []))
    polymorphs = sorted(str(p) for p in (cfg.get("polymorphs") or []))
    apps = sorted(str(a) for a in (cfg.get("apps") or []))
    return {
        "models": models,
        "plugins": plugins,
        "polymorphs": polymorphs,
        "apps": apps,
        "tier": cfg.get("tier"),
        "family": cfg.get("family"),
        "build_perovskites": cfg.get("build_perovskites"),
        "fmax": cfg.get("fmax"),
        "max_steps": cfg.get("max_steps"),
        "device": cfg.get("device"),
        "dtype": cfg.get("dtype"),
        "eos": cfg.get("eos"),
        "rattle": cfg.get("rattle"),
        "md": cfg.get("md"),
        "params": cfg.get("params") or {},
        "plugin_params": cfg.get("plugin_params") or {},
        "global": cfg.get("global") or {},
    }


def cache_key(item: dict[str, Any], cfg: dict[str, Any]) -> str:
    """Compute a deterministic SHA256 hex digest for (item, cfg)."""
    payload = {
        "v": 1,
        "item": _item_digest_payload(item or {}),
        "cfg": _cfg_digest_payload(cfg or {}),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _cache_path(cache_dir: str | Path, key: str) -> Path:
    safe_key = "".join(c for c in str(key) if c.isalnum() or c in ("-", "_"))
    if not safe_key:
        raise ValueError("Invalid cache key")
    return Path(cache_dir) / f"{safe_key}.json"


def load_cached(cache_dir: str | Path, key: str) -> dict[str, Any] | None:
    """Load a cached result row by key, returning None if missing or corrupt."""
    path = _cache_path(cache_dir, key)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def save_cached(cache_dir: str | Path, key: str, row: dict[str, Any]) -> Path:
    """Atomically save a result row to cache_dir/<key>.json using UTF-8."""
    target = _cache_path(cache_dir, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
    return target


class RunQueue:
    """Ordered FIFO queue for screening jobs with optional atomic JSON persistence."""

    def __init__(self, queue_file: str | Path | None = None) -> None:
        self._queue_file = Path(queue_file) if queue_file is not None else None
        self._items: list[dict[str, Any]] = []
        if self._queue_file is not None:
            self._load()

    def _load(self) -> None:
        if self._queue_file is None or not self._queue_file.is_file():
            self._items = []
            return
        try:
            data = json.loads(self._queue_file.read_text(encoding="utf-8"))
            self._items = [dict(x) for x in data] if isinstance(data, list) else []
        except (OSError, ValueError, TypeError):
            self._items = []

    def _save(self) -> None:
        if self._queue_file is None:
            return
        self._queue_file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._items, ensure_ascii=False, indent=2)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{self._queue_file.stem}.", suffix=".tmp", dir=str(self._queue_file.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self._queue_file)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise

    def enqueue(self, job: dict[str, Any]) -> dict[str, Any]:
        """Append a job to the end of the queue and persist if configured."""
        entry = dict(job)
        entry.setdefault("id", uuid.uuid4().hex[:12])
        entry.setdefault("status", "queued")
        entry.setdefault("queued_at", time.time())
        self._items.append(entry)
        self._save()
        return dict(entry)

    def pop(self) -> dict[str, Any] | None:
        """Remove and return the oldest queued job, or None if empty."""
        if not self._items:
            return None
        entry = self._items.pop(0)
        self._save()
        return dict(entry)

    def peek(self) -> dict[str, Any] | None:
        """Return the oldest queued job without removing it."""
        return dict(self._items[0]) if self._items else None

    def list(self) -> list[dict[str, Any]]:
        """Return a copy of all queued jobs in execution order."""
        return [dict(item) for item in self._items]

    def remove(self, job_id: str) -> bool:
        """Remove a job by id; return True if removed."""
        for idx, item in enumerate(self._items):
            if item.get("id") == job_id:
                self._items.pop(idx)
                self._save()
                return True
        return False

    def clear(self) -> int:
        """Remove all queued jobs and return how many were cleared."""
        count = len(self._items)
        self._items.clear()
        self._save()
        return count

    def __len__(self) -> int:
        return len(self._items)
