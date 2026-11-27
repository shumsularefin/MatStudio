"""Worker run logging, pause/stop control markers, and ETA progress tracking."""
from __future__ import annotations

import time
from pathlib import Path

# Rough cost model: seconds per (atom * optimiser step) on one CPU core-set.
SPEED = {
    "mace-mp-0-small": 0.0075,
    "mace-mp-0-medium": 0.016,
    "mace-mpa-0-medium": 0.03,
    "mace-omat-0-medium": 0.03,
    "mace-mp-0-large": 0.05,
}
EXPECTED_STEPS = 60


def _resolve_emit(emit_fn):
    if emit_fn is not None:
        return emit_fn
    from .worker import emit
    return emit


def fmt_s(s) -> str:
    """Format duration in seconds into human-readable text."""
    s = int(s)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


class RunLog:
    """Append-only file logger (run.log / errors.log) that also emits GUI events."""

    def __init__(self, run_dir: Path, emit_fn=None):
        run_dir = Path(run_dir)
        self.f = open(run_dir / "run.log", "a", encoding="utf-8")
        self.err = run_dir / "errors.log"
        self._emit = _resolve_emit(emit_fn)

    def __call__(self, msg, level: str = "info") -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {level.upper():5s} {msg}"
        self.f.write(line + "\n")
        self.f.flush()
        self._emit("log", level=level, msg=str(msg))

    def error(self, item: str, msg: str, tb: str = "") -> None:
        with open(self.err, "a", encoding="utf-8") as e:
            e.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')}  {item}\n{msg}\n{tb}\n")
        self(f"{item}: {msg}", "error")
        self._emit("error", item=item, msg=str(msg), tb=tb)

    def close(self) -> None:
        try:
            if not self.f.closed:
                self.f.close()
        except Exception:
            pass


class Control:
    """Pause / stop handling through marker files written by the GUI."""

    def __init__(self, run_dir: Path, emit_fn=None):
        self.d = Path(run_dir) / "control"
        self.d.mkdir(parents=True, exist_ok=True)
        self._paused = False
        self.paused_time = 0.0
        self._emit = _resolve_emit(emit_fn)

    def check(self) -> None:
        from .mlip import Cancelled

        if (self.d / "stop").exists():
            raise Cancelled()
        if (self.d / "pause").exists():
            t0 = time.time()
            self._emit("state", state="paused")
            while (self.d / "pause").exists():
                if (self.d / "stop").exists():
                    raise Cancelled()
                time.sleep(0.25)
            self.paused_time += time.time() - t0
            self._emit("state", state="running")

    @property
    def stopped(self) -> bool:
        return (self.d / "stop").exists()


class Progress:
    """Self-calibrating per-item and overall run progress / ETA estimator."""

    def __init__(self, items_est, control: Control | None = None, emit_fn=None):
        self.est = list(items_est)
        self.total = sum(self.est) or 1.0
        self.done_est = 0.0
        self.done_real = 0.0
        self.t0 = time.time()
        self.item_t0 = self.t0
        self.cur_est = 0.0
        self.cur_frac = 0.0
        self.i = 0
        self.last = 0.0
        self.control = control
        self._emit = _resolve_emit(emit_fn)

    def start_item(self, i: int) -> None:
        self.i = i
        self.cur_est = self.est[i]
        self.cur_frac = 0.0
        self.item_t0 = time.time()

    def stage(self, frac: float, stage: str = "", force: bool = False, **extra) -> None:
        self.cur_frac = max(self.cur_frac, min(0.99, frac))
        now = time.time()
        if not force and now - self.last < 0.4:
            return
        self.last = now
        paused = self.control.paused_time if self.control is not None else 0.0
        elapsed = now - self.t0 - paused
        done = self.done_est + self.cur_est * self.cur_frac
        pct = 100 * done / self.total
        if self.done_est > 0 and self.done_real > 0:
            ratio = self.done_real / self.done_est
        elif done > 0 and elapsed > 3:
            ratio = elapsed / max(done, 1e-6)
        else:
            ratio = 1.0
        ratio = min(max(ratio, 0.05), 50)
        eta = (self.total - done) * ratio
        self._emit(
            "progress",
            pct=round(pct, 2),
            eta_s=round(eta, 1),
            elapsed_s=round(elapsed, 1),
            item_index=self.i,
            n_items=len(self.est),
            stage=stage,
            item_pct=round(100 * self.cur_frac, 1),
            **extra,
        )

    def finish_item(self) -> None:
        self.done_est += self.cur_est
        self.done_real += time.time() - self.item_t0
        self.stage(0.0, "next", force=True)
