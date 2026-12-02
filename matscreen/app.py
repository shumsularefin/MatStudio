"""
MatScreen Studio - desktop application.

The GUI is a local web page (HTML/CSS/JS in ./web) shown in a native window
(pywebview / Edge WebView2). If pywebview is missing it opens in your browser.
Calculations run in a separate "engine" Python process (worker.py) that has
the ML packages, so the window never freezes and runs can be paused/cancelled.

Nothing leaves your computer: the server listens on 127.0.0.1 only.
"""
from __future__ import annotations

import collections
import json
import mimetypes
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import APP_NAME, __version__
from .applications import APPLICATIONS, GLOBAL_PARAMS
from .capabilities_catalog import CAPABILITIES_44, CAPABILITY_CATEGORIES
from .catalog import ALGORITHMS, FAMILIES, MLIP_MODELS, TIERS, TILT_GLAZER, TILT_NAMES

FROZEN = getattr(sys, "frozen", False)
# In the .exe the package source is shipped in a separate "engine_src" folder so that the engine
# Python (which has torch / MACE) imports it without picking up the exe's own bundled libraries.
if FROZEN:
    APP_ROOT = Path(getattr(sys, "_MEIPASS")) / "engine_src"
    PKG_DIR = APP_ROOT / "matscreen"
else:
    PKG_DIR = Path(__file__).resolve().parent
    APP_ROOT = PKG_DIR.parent                   # folder that contains the matscreen package
WEB_DIR = PKG_DIR / "web"
USER_DIR = Path.home() / ".matscreen"
# Portable edition: the folder that holds the app plus engine/ (a private Python with all the maths)
# and models/ (pre-downloaded model weights). The Linux launcher sets MATSCREEN_HOME; the Windows .exe
# lives in that folder itself.
PORTABLE_ROOT = Path(os.environ.get("MATSCREEN_HOME") or (Path(sys.executable).resolve().parent if FROZEN else APP_ROOT))
STABLE_PORT = 47615                             # same port every launch -> the window remembers its state


def _runtime_dirs():
    # new layout keeps everything but the start file in runtime/; older builds had engine/ at the top
    return (PORTABLE_ROOT / "runtime", PORTABLE_ROOT)


def bundled_engine():
    """Return the private engine Python shipped with the portable edition, or None."""
    for r in _runtime_dirs():
        for p in (r / "engine" / "python.exe", r / "engine" / "bin" / "python3", r / "engine" / "bin" / "python"):
            if p.is_file():
                return p
    return None


def bundled_models_dir():
    return next((r / "models" for r in _runtime_dirs() if (r / "models").is_dir()), None)


def ensure_shortcuts():
    """Portable edition, first launch: put a MatScreen Studio shortcut on the Desktop and in the
    Start menu / applications menu. Done once per folder location, so a deleted shortcut stays deleted."""
    if not bundled_engine():
        return
    target = str(Path(sys.executable).resolve()) if FROZEN else str(PORTABLE_ROOT / "MatScreenStudio")
    ui = SETTINGS.setdefault("ui", {})
    if ui.get("shortcut_target") == target or not Path(target).exists():
        return
    try:
        if os.name == "nt":
            ps = ("$s=New-Object -ComObject WScript.Shell;"
                  "foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){"
                  "$l=$s.CreateShortcut((Join-Path $d 'MatScreen Studio.lnk'));$l.TargetPath=$env:MS_T;"
                  "$l.WorkingDirectory=(Split-Path $env:MS_T);$l.IconLocation=$env:MS_T+',0';"
                  "$l.Description='ML screening of inorganic crystals';$l.Save()}")
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=30,
                           env=dict(os.environ, MS_T=target), creationflags=0x08000000, capture_output=True)
        else:
            icon = PORTABLE_ROOT / "runtime" / "app" / "matscreen.png"
            entry = ("[Desktop Entry]\nType=Application\nName=MatScreen Studio\n"
                     "Comment=ML screening of inorganic crystals\n"
                     f'Exec="{target}"\nIcon={icon}\nTerminal=false\nCategories=Science;Education;\n')
            apps = Path.home() / ".local" / "share" / "applications"
            places = [apps] + [d for d in (Path.home() / "Desktop",) if d.is_dir()]
            for d in places:
                d.mkdir(parents=True, exist_ok=True)
                f = d / "matscreen-studio.desktop"
                f.write_text(entry, encoding="utf-8")
                f.chmod(0o755)
                subprocess.run(["gio", "set", str(f), "metadata::trusted", "true"], capture_output=True, timeout=10)
        ui["shortcut_target"] = target
        save_settings(SETTINGS)
    except Exception:
        pass
SETTINGS_FILE = USER_DIR / "settings.json"
WINDOW = None                                   # pywebview window, if any

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


# ============================================================================= settings
def default_output_dir():
    d = Path.home() / "Documents" / "MatScreen Runs"
    return str(d)


def find_engine_candidates():
    c = []
    if not FROZEN:
        c.append(sys.executable)
    home = Path.home()
    be = bundled_engine()
    if be:
        c.insert(0, str(be))
    for p in [home / "mlip-env" / "Scripts" / "python.exe", home / "mlip-env" / "bin" / "python",
              APP_ROOT / "engine" / "Scripts" / "python.exe", APP_ROOT / "engine" / "python.exe",
              APP_ROOT.parent / "engine" / "Scripts" / "python.exe",
              home / ".matscreen" / "engine" / "Scripts" / "python.exe"]:
        if p.exists():
            c.append(str(p))
    for name in ("python", "python3"):
        w = shutil.which(name)
        if w and "WindowsApps" not in w:
            c.append(w)
    seen, out = set(), []
    for x in c:
        k = os.path.normcase(os.path.abspath(x))
        if k not in seen:
            seen.add(k); out.append(x)
    return out


def load_settings():
    s = {}
    try:
        s = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    s.setdefault("output_dir", default_output_dir())
    s.setdefault("recent_runs", [])
    s.setdefault("theme", "auto")
    s.setdefault("ui", {})
    be = bundled_engine()
    if be and s.get("engine_choice") != "custom":
        # the portable edition always uses its own engine unless the user picked another one in Settings
        s["engine_python"] = str(be)
        # one engine runs every backend, including the ones written for the separate "py312" engine
        s["engines"] = {"default": str(be), "py312": str(be)}
    elif not s.get("engine_python") or not Path(s["engine_python"]).exists():
        cands = find_engine_candidates()
        # prefer an environment that already has mace
        s["engine_python"] = next((c for c in cands if "mlip-env" in c), cands[0] if cands else "")
    engines = s.get("engines")
    if not isinstance(engines, dict):
        engines = {}
    # forget engines whose Python was deleted (e.g. an old "py312" folder); its models then use the default
    engines = {k: v for k, v in engines.items() if k == "default" or (isinstance(v, str) and Path(v).exists())}
    if not engines.get("default"):
        engines["default"] = s.get("engine_python") or sys.executable
    s["engines"] = engines
    return s


def save_settings(s):
    USER_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(s, indent=1), encoding="utf-8")


SETTINGS = load_settings()


def engine_cmd(*args):
    py = (SETTINGS.get("engines") or {}).get("default") or SETTINGS.get("engine_python") or sys.executable
    return [py, "-u", "-X", "utf8", "-m", "matscreen.worker", *args]


def extras_dir():
    """Writable folder for optional packages installed from the Models page (portable edition)."""
    return USER_DIR / "extras"


def engine_env():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(APP_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    md = bundled_models_dir()
    if md:
        env["MATSCREEN_MODELS_DIR"] = str(md)
    if bundled_engine():
        # optional models' packages go to a per-user folder so the app folder can stay read-only
        env["PYTHONUSERBASE"] = str(extras_dir())
    # the engine reads which Python runs which backend from here (settings.json may be stale)
    env["MATSCREEN_ENGINES"] = json.dumps(SETTINGS.get("engines") or {})
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONWARNINGS"] = "ignore"
    env["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = env.get("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
    return env


NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def run_engine_once(args, timeout=300):
    p = subprocess.run(engine_cmd(*args), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=engine_env(), cwd=str(APP_ROOT), timeout=timeout, creationflags=NO_WINDOW)
    lines = [l for l in p.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        raise RuntimeError((p.stderr or p.stdout or "engine produced no output")[-3000:])
    return json.loads(lines[-1])


# ============================================================================= system monitor

# ---- GPU telemetry (zero-dependency: ctypes NVML primary, nvidia-smi fallback) ----
import ctypes
import ctypes.util

_nvml = None          # ctypes handle, set once
_nvml_failed = False  # skip retries after first failure


def _init_nvml():
    """Try to load the NVML shared library once.  Returns True on success."""
    global _nvml, _nvml_failed
    if _nvml is not None:
        return True
    if _nvml_failed:
        return False
    try:
        if os.name == "nt":
            # Windows: nvml.dll is usually in System32 or beside the driver
            _nvml = ctypes.WinDLL("nvml.dll")
        else:
            path = ctypes.util.find_library("nvidia-ml") or "libnvidia-ml.so.1"
            _nvml = ctypes.CDLL(path)
        rc = _nvml.nvmlInit_v2()
        if rc != 0:
            _nvml = None
            _nvml_failed = True
            return False
        return True
    except Exception:
        _nvml_failed = True
        return False


def _probe_gpu_nvml():
    """Read GPU metrics via NVML ctypes.  Returns dict or None."""
    if not _init_nvml():
        return None
    try:
        # device handle for GPU 0
        handle = ctypes.c_void_p()
        if _nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)) != 0:
            return None

        # name
        buf = ctypes.create_string_buffer(256)
        _nvml.nvmlDeviceGetName(handle, buf, 256)
        name = buf.value.decode("utf-8", errors="replace").strip() or None

        # utilisation
        class _Util(ctypes.Structure):
            _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]
        util = _Util()
        gpu_pct = None
        if _nvml.nvmlDeviceGetUtilizationRates(handle, ctypes.byref(util)) == 0:
            gpu_pct = float(util.gpu)

        # memory
        class _Mem(ctypes.Structure):
            _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]
        mem = _Mem()
        vram_used = vram_total = vram_pct = None
        if _nvml.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(mem)) == 0:
            vram_used = round(mem.used / 1024**3, 2)
            vram_total = round(mem.total / 1024**3, 1)
            vram_pct = round(mem.used / max(mem.total, 1) * 100, 1)

        return {"gpu_available": True, "gpu_name": name, "gpu_util": gpu_pct,
                "vram_used_gb": vram_used, "vram_total_gb": vram_total, "vram_pct": vram_pct,
                "gpu_source": "nvml"}
    except Exception:
        return None


def _probe_gpu_smi():
    """Fallback: parse nvidia-smi CSV output.  Returns dict or None."""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
            creationflags=NO_WINDOW if os.name == "nt" else 0,
        )
        if r.returncode != 0 or not r.stdout.strip():
            return None
        parts = [p.strip() for p in r.stdout.strip().split("\n")[0].split(",")]
        if len(parts) < 4:
            return None
        name = parts[0] if parts[0] and parts[0] != "[N/A]" else None
        gpu_util = float(parts[1]) if parts[1] not in ("", "[N/A]", "[Not Supported]") else None
        mem_used = float(parts[2]) if parts[2] not in ("", "[N/A]", "[Not Supported]") else None  # MiB
        mem_total = float(parts[3]) if parts[3] not in ("", "[N/A]", "[Not Supported]") else None  # MiB
        vram_used = round(mem_used / 1024, 2) if mem_used is not None else None
        vram_total = round(mem_total / 1024, 1) if mem_total is not None else None
        vram_pct = round(mem_used / max(mem_total, 1) * 100, 1) if mem_used is not None and mem_total else None
        return {"gpu_available": True, "gpu_name": name, "gpu_util": gpu_util,
                "vram_used_gb": vram_used, "vram_total_gb": vram_total, "vram_pct": vram_pct,
                "gpu_source": "nvidia-smi"}
    except Exception:
        return None


def _gpu_unavailable():
    return {"gpu_available": False, "gpu_name": None, "gpu_util": None,
            "vram_used_gb": None, "vram_total_gb": None, "vram_pct": None, "gpu_source": None}


def probe_gpu():
    """Return GPU telemetry dict.  Always returns a dict (never raises)."""
    return _probe_gpu_nvml() or _probe_gpu_smi() or _gpu_unavailable()


class SysMon:
    def __init__(self):
        self.hist = collections.deque(maxlen=300)
        self.latest = {}
        self.watch_pid = None
        self._proc_cache = {}
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        if psutil is None:
            return
        psutil.cpu_percent(percpu=True)
        while True:
            time.sleep(1.0)
            try:
                per = psutil.cpu_percent(percpu=True)
                vm = psutil.virtual_memory()
                d = {"t": time.time(), "cpu": round(sum(per) / len(per), 1), "per_core": per,
                     "ram_pct": vm.percent, "ram_used_gb": round(vm.used / 1e9, 2), "ram_total_gb": round(vm.total / 1e9, 1)}
                d.update(self.proc_stats())
                try:
                    f = psutil.cpu_freq()
                    d["freq_mhz"] = round(f.current) if f else None
                except Exception:
                    pass
                # GPU telemetry (never disrupts CPU/RAM)
                try:
                    d.update(probe_gpu())
                except Exception:
                    d.update(_gpu_unavailable())
                self.latest = d
                self.hist.append({"t": d["t"], "cpu": d["cpu"], "proc_cpu": d.get("proc_cpu"),
                                  "ram": d["ram_pct"], "gpu": d.get("gpu_util")})
            except Exception:
                pass

    def proc_stats(self):
        pid = self.watch_pid
        if not pid:
            return {}
        try:
            p = psutil.Process(pid)
            procs = [p] + p.children(recursive=True)
            cpu = 0.0
            rss = 0
            threads = 0
            for q in procs:
                if q.pid not in self._proc_cache:
                    self._proc_cache[q.pid] = q
                    q.cpu_percent(None)
                    continue
                cpu += self._proc_cache[q.pid].cpu_percent(None)
                rss += q.memory_info().rss
                threads += q.num_threads()
            n = psutil.cpu_count() or 1
            return {"proc_cpu": round(cpu / n, 1), "proc_rss_gb": round(rss / 1e9, 2), "proc_threads": threads}
        except Exception:
            return {}


SYSMON = SysMon()


# ============================================================================= jobs
class Job:
    def __init__(self, kind, cfg, run_dir: Path):
        self.kind, self.cfg, self.run_dir = kind, cfg, run_dir
        self.state = "starting"
        self.logs = collections.deque(maxlen=20000)
        self.seq = 0
        self.errors = []
        self.results = []
        self.progress = {"pct": 0, "eta_s": None, "elapsed_s": 0, "stage": "starting", "item_index": 0, "n_items": 0}
        self.plan = {}
        self.current_item = None
        self.opt = collections.deque(maxlen=600)       # live convergence points of the current relaxation
        self.opt_label = None
        self.done = None
        self.train_result = None
        self.t0 = time.time()
        self.lock = threading.Lock()
        self.proc = None

    def add_log(self, level, msg):
        with self.lock:
            self.seq += 1
            self.logs.append({"i": self.seq, "t": time.time(), "level": level, "msg": msg})

    def handle(self, ev):
        k = ev.get("type")
        if k == "log":
            self.add_log(ev.get("level", "info"), ev.get("msg", ""))
        elif k == "progress":
            self.progress = ev
            if self.state == "starting":
                self.state = "running"
        elif k == "opt":
            key = f"{self.current_item}|{ev.get('label')}"
            with self.lock:
                if key != self.opt_label:
                    self.opt.clear()
                    self.opt_label = key
                self.opt.append([ev["step"], ev["fmax"], ev["energy"]])
        elif k == "item":
            self.current_item = ev.get("name")
        elif k == "result":
            with self.lock:
                self.results.append(ev["row"])
        elif k == "error":
            with self.lock:
                self.errors.append({"t": time.time(), "item": ev.get("item"), "msg": ev.get("msg"), "tb": ev.get("tb", "")})
        elif k == "plan":
            self.plan = ev
            self.progress["n_items"] = ev.get("n_items", 0)
        elif k == "state":
            if self.state not in ("cancelling",):
                self.state = ev.get("state", self.state)
        elif k == "done":
            self.done = ev
            self.state = ev.get("status", "completed")
        elif k == "train_done":
            self.train_result = ev.get("result")

    def start(self):
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "config.json").write_text(json.dumps(self.cfg, indent=1), encoding="utf-8")
        mode = "train" if self.kind == "train" else "run"
        cmd = engine_cmd(mode, str(self.run_dir))
        self.add_log("info", f"engine: {cmd[0]}")
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(APP_ROOT),
                                         env=engine_env(), text=True, encoding="utf-8", errors="replace",
                                         bufsize=1, creationflags=NO_WINDOW)
        except Exception as e:
            self.state = "failed"
            self.errors.append({"t": time.time(), "item": "engine", "msg": f"could not start the engine: {e}",
                                "tb": traceback.format_exc()})
            self.add_log("error", f"could not start engine '{cmd[0]}': {e}. Open Settings > Engine.")
            return
        SYSMON.watch_pid = self.proc.pid
        threading.Thread(target=self._read_out, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        threading.Thread(target=self._wait, daemon=True).start()

    def _read_out(self):
        for line in self.proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("@@EV "):
                try:
                    self.handle(json.loads(line[5:]))
                except Exception:
                    self.add_log("debug", line)
            elif line.strip():
                self.add_log("engine", line.strip())

    def _read_err(self):
        buf = []
        for line in self.proc.stderr:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            low = line.lower()
            noisy = any(s in low for s in ("warning", "warn(", "warnings.warn", "cuequivariance", "torch.load",
                                           "weights_only", "_jd, _w3j"))
            self.add_log("stderr" if noisy else "engine", line)
            buf.append(line)
            if "Traceback" in line or "Error" in line:
                pass
        self._stderr_tail = buf[-60:]

    def _wait(self):
        rc = self.proc.wait()
        time.sleep(0.3)
        if self.done is None:
            tail = "\n".join(getattr(self, "_stderr_tail", [])[-40:])
            if self.state == "cancelling":
                self.state = "cancelled"
            else:
                self.state = "failed"
                self.errors.append({"t": time.time(), "item": "engine",
                                    "msg": f"engine process ended unexpectedly (exit code {rc})", "tb": tail})
                self.add_log("error", f"engine process ended unexpectedly (exit code {rc})")
        SYSMON.watch_pid = None
        remember_run(self.run_dir)

    def control(self, action):
        cdir = self.run_dir / "control"
        cdir.mkdir(exist_ok=True, parents=True)
        if action == "pause":
            (cdir / "pause").write_text("1"); self.state = "paused"
            self.add_log("warn", "pause requested - the engine stops after the current step")
        elif action == "resume":
            try:
                (cdir / "pause").unlink()
            except FileNotFoundError:
                pass
            self.state = "running"; self.add_log("info", "resumed")
        elif action == "cancel":
            (cdir / "stop").write_text("1")
            try:
                (cdir / "pause").unlink()
            except FileNotFoundError:
                pass
            self.state = "cancelling"
            self.add_log("warn", "cancel requested - results so far will be saved")
            threading.Thread(target=self._kill_later, daemon=True).start()

    def _kill_later(self):
        time.sleep(25)
        if self.proc and self.proc.poll() is None:
            self.add_log("warn", "engine did not stop in time - terminating it")
            try:
                for c in psutil.Process(self.proc.pid).children(recursive=True):
                    c.kill()
            except Exception:
                pass
            self.proc.kill()

    def status(self, since_log=0, since_res=0, since_err=0):
        with self.lock:
            logs = [l for l in self.logs if l["i"] > since_log][-1500:]
            res = self.results[since_res:]
            errs = self.errors[since_err:]
            opt = list(self.opt)
        return {"kind": self.kind, "state": self.state, "progress": self.progress, "plan": {k: v for k, v in self.plan.items() if k != "names"},
                "current_item": self.current_item, "logs": logs, "results": res, "n_results": len(self.results),
                "errors": errs, "n_errors": len(self.errors), "opt": opt, "opt_label": self.opt_label,
                "run_dir": str(self.run_dir), "done": self.done, "train_result": self.train_result,
                "started": self.t0, "cfg": self.cfg}


JOB: Job | None = None


def remember_run(run_dir):
    r = [str(run_dir)] + [x for x in SETTINGS.get("recent_runs", []) if x != str(run_dir)]
    SETTINGS["recent_runs"] = r[:60]
    save_settings(SETTINGS)


def list_runs():
    out = []
    for p in SETTINGS.get("recent_runs", []):
        d = Path(p)
        if not (d / "config.json").exists():
            continue
        info = {"path": str(d), "name": d.name, "mtime": d.stat().st_mtime}
        try:
            cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
            info.update(kind=cfg.get("kind", "screen"), tier=cfg.get("tier"), apps=cfg.get("applications"),
                        source=cfg.get("source"))
        except Exception:
            pass
        rj = d / "results.json"
        if rj.exists():
            try:
                j = json.loads(rj.read_text(encoding="utf-8"))
                info["status"] = j.get("status", "completed")
                info["n"] = len(j.get("results", [])) if isinstance(j.get("results"), list) else None
            except Exception:
                info["status"] = "unreadable"
        else:
            info["status"] = "incomplete"
        out.append(info)
    return out


# ============================================================================= dialogs / OS
def pick_path(kind="folder", start=""):
    """Native file / folder dialog. Uses pywebview when available, tkinter otherwise."""
    if WINDOW is not None:
        import webview
        try:
            ft = {"folder": webview.FileDialog.FOLDER, "file": webview.FileDialog.OPEN, "save": webview.FileDialog.SAVE}
        except AttributeError:
            ft = {"folder": webview.FOLDER_DIALOG, "file": webview.OPEN_DIALOG, "save": webview.SAVE_DIALOG}
        r = WINDOW.create_file_dialog(ft.get(kind, ft["file"]), directory=start or "")
        if not r:
            return None
        return r[0] if isinstance(r, (list, tuple)) else r
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        r = filedialog.askdirectory(initialdir=start or None) if kind == "folder" else \
            filedialog.askopenfilename(initialdir=start or None)
        root.destroy()
        return r or None
    except Exception:
        return None


def open_path(p):
    p = str(p)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    if os.name == "nt":
        os.startfile(p)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def system_info():
    d = {"app": APP_NAME, "version": __version__, "frozen": FROZEN, "os": sys.platform,
         "portable": bundled_engine() is not None, "portable_root": str(PORTABLE_ROOT),
         "cpu_count": os.cpu_count(), "python_gui": sys.version.split()[0], "native_window": WINDOW is not None}
    if psutil:
        d["cpu_physical"] = psutil.cpu_count(logical=False)
        d["ram_total_gb"] = round(psutil.virtual_memory().total / 1e9, 1)
    try:
        import platform
        d["cpu_name"] = platform.processor() or platform.machine()
        d["platform"] = platform.platform()
    except Exception:
        pass
    # Static GPU metadata (non-breaking, optional)
    try:
        g = probe_gpu()
        if g.get("gpu_available"):
            d["gpu_name"] = g.get("gpu_name")
            d["vram_total_gb"] = g.get("vram_total_gb")
    except Exception:
        pass
    return d


def meta():
    SETTINGS["examples_dir"] = str(APP_ROOT / "examples" / "structures")
    return {"applications": APPLICATIONS, "global_params": GLOBAL_PARAMS, "tiers": TIERS, "models": MLIP_MODELS,
            "families": FAMILIES, "algorithms": ALGORITHMS, "tilts": TILT_NAMES, "tilt_glazer": TILT_GLAZER,
            "capability_categories": CAPABILITY_CATEGORIES, "capabilities_44": CAPABILITIES_44,
            "settings": SETTINGS, "system": system_info(), "engine_candidates": find_engine_candidates()}


def new_run_dir(cfg):
    out = Path(cfg.get("output_dir") or SETTINGS["output_dir"])
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (cfg.get("run_name") or "screening"))[:60]
    d = out / f"{time.strftime('%Y%m%d-%H%M%S')}_{name}"
    return d


# ============================================================================= HTTP API
class Handler(BaseHTTPRequestHandler):
    server_version = "MatScreen/" + __version__

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/meta":
                return self._send(200, meta())
            if u.path == "/api/models/downloads":
                return self._send(200, DOWNLOADS.status())
            if u.path == "/api/status":
                return self._send(200, {"job": JOB.status(int(q.get("log", 0)), int(q.get("res", 0)), int(q.get("err", 0)))
                                        if JOB else None, "sys": SYSMON.latest,
                                        "hist": list(SYSMON.hist)[-int(q.get("hist", 120)):]})
            if u.path == "/api/runs":
                return self._send(200, list_runs())
            if u.path == "/api/file":
                p = Path(q["path"]).resolve()
                if p.suffix.lower() not in (".html", ".csv", ".json", ".log", ".txt", ".cif"):
                    return self._send(403, {"error": "not allowed"})
                allowed_roots = [
                    Path.cwd().resolve(),
                    (Path.home() / "Documents" / "MatScreen Studio").resolve(),
                    (Path.home() / ".matscreen").resolve(),
                ]
                if JOB and JOB.get("run_dir"):
                    allowed_roots.append(Path(JOB["run_dir"]).resolve())
                if not any(root == p or root in p.parents for root in allowed_roots):
                    return self._send(403, {"error": "path outside allowed roots"})
                if not p.is_file():
                    return self._send(404, {"error": "not found"})
                ctype = mimetypes.guess_type(str(p))[0] or "text/plain"
                return self._send(200, p.read_bytes(), ctype + "; charset=utf-8")
            # static files
            path = u.path.lstrip("/") or "index.html"
            f = (WEB_DIR / path).resolve()
            if WEB_DIR.resolve() not in f.parents and f != WEB_DIR.resolve() or not f.is_file():
                return self._send(404, {"error": "not found"})
            ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            return self._send(200, f.read_bytes(), ctype)
        except Exception as e:
            return self._send(500, {"error": str(e), "tb": traceback.format_exc()})

    def do_POST(self):
        global JOB
        u = urlparse(self.path)
        try:
            b = self._json()
            if u.path == "/api/run":
                if JOB and JOB.state in ("starting", "running", "paused", "cancelling"):
                    return self._send(409, {"error": "a calculation is already running"})
                kind = b.pop("kind", "screen")
                b.setdefault("output_dir", SETTINGS["output_dir"])
                d = new_run_dir(b)
                b["kind"] = kind
                JOB = Job(kind, b, d)
                JOB.start()
                remember_run(d)
                return self._send(200, {"ok": True, "run_dir": str(d)})
            if u.path == "/api/control":
                if not JOB:
                    return self._send(400, {"error": "no job"})
                JOB.control(b.get("action"))
                return self._send(200, {"ok": True, "state": JOB.state})
            if u.path == "/api/scan":
                import tempfile
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
                    json.dump(b, f)
                try:
                    return self._send(200, run_engine_once(["scan", f.name], timeout=240))
                finally:
                    os.unlink(f.name)
            if u.path == "/api/doctor":
                if b.get("engine_python"):
                    SETTINGS["engine_python"] = b["engine_python"]
                    SETTINGS.setdefault("engines", {})["default"] = b["engine_python"]
                return self._send(200, run_engine_once(["doctor"], timeout=240))
            if u.path == "/api/install":
                return self._send(200, install_packages(b.get("packages") or []))
            if u.path == "/api/models/download":
                return self._send(200, DOWNLOADS.start(str(b.get("model") or "")))
            if u.path == "/api/settings":
                if b.get("engine_python") and b["engine_python"] != SETTINGS.get("engine_python"):
                    be = bundled_engine()
                    SETTINGS["engine_choice"] = "bundled" if be and Path(b["engine_python"]) == be else "custom"
                SETTINGS.update({k: v for k, v in b.items() if k in ("engine_python", "output_dir", "theme")})
                if isinstance(b.get("ui"), dict):
                    SETTINGS.setdefault("ui", {}).update({str(k): v for k, v in b["ui"].items()
                                                          if isinstance(v, (bool, int, float, str))})
                if isinstance(b.get("engines"), dict):
                    merged = dict(SETTINGS.get("engines") or {})
                    for k, v in b["engines"].items():
                        if isinstance(k, str):
                            if v:
                                merged[k] = str(v)
                            else:
                                merged.pop(k, None)
                    merged.setdefault("default", SETTINGS.get("engine_python") or sys.executable)
                    SETTINGS["engines"] = merged
                    if "default" in b["engines"] and b["engines"]["default"]:
                        SETTINGS["engine_python"] = str(b["engines"]["default"])
                elif "engine_python" in b and b["engine_python"]:
                    SETTINGS.setdefault("engines", {})["default"] = str(b["engine_python"])
                save_settings(SETTINGS)
                return self._send(200, SETTINGS)
            if u.path == "/api/pick":
                return self._send(200, {"path": pick_path(b.get("kind", "folder"), b.get("start", ""))})
            if u.path == "/api/open":
                open_path(b["path"])
                return self._send(200, {"ok": True})
            if u.path == "/api/load_run":
                d = Path(b["path"])
                j = json.loads((d / "results.json").read_text(encoding="utf-8"))
                j["run_dir"] = str(d)
                return self._send(200, j)
            if u.path == "/api/custom_models":
                out = []
                cdir = USER_DIR / "custom_models"
                for p in sorted(cdir.glob("*.json")) if cdir.exists() else []:
                    try:
                        c = json.loads(p.read_text(encoding="utf-8")); c["path"] = str(p.with_suffix(".joblib")); out.append(c)
                    except Exception:
                        pass
                return self._send(200, out)
            if u.path == "/api/window":
                if WINDOW is not None:
                    a = b.get("action")
                    if a == "close":
                        threading.Thread(target=WINDOW.destroy, daemon=True).start()
                    elif a == "minimize":
                        WINDOW.minimize()
                    elif a == "zoom":
                        WINDOW.toggle_fullscreen()
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "unknown endpoint"})
        except Exception as e:
            return self._send(500, {"error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()})


INSTALL_LOG = collections.deque(maxlen=400)


class Downloads:
    """One model download at a time, run in the engine (`worker fetch <model>`), progress polled by the UI."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.state = {}             # model -> {"status": running|done|failed, "msg": str, "log": [..]}

    def start(self, model):
        if not model or not all(c.isalnum() or c in "-_." for c in model):
            return {"ok": False, "error": "unknown model"}
        with self.lock:
            if self.proc and self.proc.poll() is None:
                return {"ok": False, "error": "another download is still running - please wait for it to finish"}
            self.state[model] = {"status": "running", "msg": "starting...", "log": []}
            self.proc = subprocess.Popen(engine_cmd("fetch", model), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, encoding="utf-8", errors="replace", env=engine_env(),
                                         cwd=str(APP_ROOT), creationflags=NO_WINDOW)
        threading.Thread(target=self._pump, args=(model, self.proc), daemon=True).start()
        return {"ok": True}

    def _pump(self, model, proc):
        st = self.state[model]
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            if line.startswith("@@EV "):
                try:
                    ev = json.loads(line[5:])
                except Exception:
                    continue
                if ev.get("type") == "log":
                    st["msg"] = ev.get("msg", "")
                elif ev.get("type") == "done":
                    st["status"] = "done" if ev.get("status") == "completed" else "failed"
                    st["msg"] = ev.get("msg", st["msg"])
            else:
                st["log"] = (st["log"] + [line])[-40:]
        proc.wait()
        if st["status"] == "running":
            st["status"] = "done" if proc.returncode == 0 else "failed"
            if st["status"] == "failed" and st["log"]:
                st["msg"] = st["log"][-1]

    def status(self):
        return {k: {kk: vv for kk, vv in v.items() if kk != "log"} | {"tail": v["log"][-6:]} for k, v in self.state.items()}


DOWNLOADS = Downloads()


def install_packages(pkgs):
    allowed = {"numpy", "scipy", "pandas", "scikit-learn", "joblib", "ase", "pymatgen", "spglib", "torch",
               "mace-torch", "psutil", "openpyxl"}
    pkgs = [p for p in pkgs if p in allowed]
    if not pkgs:
        return {"ok": False, "error": "nothing to install"}
    cmd = [SETTINGS["engine_python"], "-m", "pip", "install", *pkgs]
    if "torch" in pkgs:
        cmd += ["--extra-index-url", "https://download.pytorch.org/whl/cpu"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600,
                       creationflags=NO_WINDOW)
    return {"ok": p.returncode == 0, "cmd": " ".join(cmd), "out": (p.stdout + p.stderr)[-6000:]}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _Server(ThreadingHTTPServer):
    # never share a port with another program (Windows SO_REUSEADDR would allow that silently)
    allow_reuse_address = False

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve(port):
    httpd = _Server(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main(argv=None):
    global WINDOW
    import argparse
    ap = argparse.ArgumentParser(description=APP_NAME)
    ap.add_argument("--browser", action="store_true", help="open in the web browser instead of an app window")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-open", action="store_true", help="only start the server (for testing)")
    ap.add_argument("--native-frame", action="store_true", help="use the Windows title bar instead of macOS-style")
    a = ap.parse_args(argv)
    port = a.port
    httpd = None
    if not port:
        # a fixed port keeps the window's saved state (tour seen, open tab...) between launches;
        # fall back to any free port if it is busy (e.g. a second copy of the app is open)
        try:
            httpd = serve(STABLE_PORT)
            port = STABLE_PORT
        except OSError:
            port = free_port()
    if httpd is None:
        serve(port)
    url = f"http://127.0.0.1:{port}/"
    print(f"{APP_NAME} {__version__} running at {url}", flush=True)
    if a.no_open:
        while True:
            time.sleep(3600)
    threading.Thread(target=ensure_shortcuts, daemon=True).start()
    if not a.browser:
        try:
            import webview
            frameless = not a.native_frame and os.name == "nt"
            WINDOW = webview.create_window(APP_NAME, url + ("?frameless=1" if frameless else ""), width=1440, height=920,
                                           min_size=(1080, 700), frameless=frameless, easy_drag=False,
                                           background_color="#F5F4EF", text_select=True)

            def on_closing():
                if JOB and JOB.proc and JOB.proc.poll() is None:
                    JOB.control("cancel")
                    try:
                        JOB.proc.kill()
                    except Exception:
                        pass
            WINDOW.events.closing += on_closing
            webview.start(private_mode=False, storage_path=str(USER_DIR / "webview"))
            return
        except Exception as e:
            print(f"native window unavailable ({e}); opening the browser", flush=True)
    webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
