# MatScreen Studio — Security & Code Review

**Scope:** `matscreen/app.py`, `matscreen/ranking.py`, `matscreen/remote.py`, `matscreen/web/js/core.js`  
**Audit Type:** Static code & security review (read-only audit; no source files modified)

---

## Executive Summary

| Area | Target | Status | Highest Severity |
| --- | --- | --- | --- |
| Local-only HTTP binding | `matscreen/app.py` | **Pass** | Informational |
| `/api/file` & path traversal | `matscreen/app.py` | **Action Needed** | **Medium** |
| Subprocess execution | `matscreen/app.py` | **Pass** | Low |
| GUI import safety (no `numpy`/`torch`) | `matscreen/app.py` | **Pass** | — |
| Formula AST evaluator (`safe_eval_formula`) | `matscreen/ranking.py` | **Pass** | Low |
| Remote SSH/SLURM quoting (`shlex.quote`) | `matscreen/remote.py` | **Pass** | Low |
| Frontend shell & XSS hygiene | `matscreen/web/js/core.js` | **Pass** | Informational |

---

## Detailed Findings

### 1. `matscreen/app.py` — Local-Only Binding (`127.0.0.1`)
- **Verification Status:** **Pass**
- **Observations:**
  - `free_port()` (lines 622–627) binds `socket.socket()` to `("127.0.0.1", 0)`.
  - `_Server(ThreadingHTTPServer)` (lines 630–637) sets `allow_reuse_address = False` and enables `socket.SO_EXCLUSIVEADDRUSE` on Windows (`os.name == "nt"`), preventing local port hijacking.
  - `serve(port)` (lines 640–644) binds `_Server(("127.0.0.1", port), Handler)`.
  - `main()` (line 658) constructs `http://127.0.0.1:{port}/`. No `0.0.0.0` or wildcard interface binding exists.
- **Finding (Informational):** POST endpoints do not validate `Origin` or `Host` headers. Because `BaseHTTPRequestHandler` does not implement `do_OPTIONS` or emit `Access-Control-Allow-Origin`, browsers block cross-origin `application/json` `fetch()` preflights, limiting exposure; however, explicit `Origin` / `Host` allowlisting (`127.0.0.1` / `localhost`) would add defense-in-depth against DNS rebinding.

### 2. `matscreen/app.py` — `/api/file` Path-Traversal Protection
- **Verification Status:** **Fail / Action Needed** (static files **Pass**, `/api/file` **Fails**)
- **Observations:**
  - **Static file serving** (lines 506–513) resolves `(WEB_DIR / path).resolve()` and verifies `WEB_DIR.resolve() in f.parents or f == WEB_DIR.resolve()` before reading. This properly blocks `../` traversal.
  - **`/api/file`** (lines 499–504):
    ```python
    if u.path == "/api/file":
        p = Path(q["path"])
        if p.suffix.lower() not in (".html", ".csv", ".json", ".log", ".txt", ".cif"):
            return self._send(403, {"error": "not allowed"})
        ctype = mimetypes.guess_type(str(p))[0] or "text/plain"
        return self._send(200, p.read_bytes(), ctype + "; charset=utf-8")
    ```
- **Findings:**
  1. **[Medium] Arbitrary local file read via `/api/file`:** `/api/file` only restricts the file extension (`.html`, `.csv`, `.json`, `.log`, `.txt`, `.cif`) and does **not** resolve `p` or constrain it to `SETTINGS["output_dir"]`, `APP_ROOT`, `USER_DIR`, or known run directories in `SETTINGS["recent_runs"]`. Any local process or local request can read arbitrary files with those extensions anywhere on the filesystem.
     - *Recommendation:* Resolve `p = Path(q["path"]).resolve()` and require it to be inside an allowed root (e.g., `Path(SETTINGS["output_dir"]).resolve()`, `APP_ROOT.resolve()`, `USER_DIR.resolve()`, or a recorded run directory in `recent_runs`). Return `400` if `path` is missing from `q`.
  2. **[Low] Unvalidated paths in `/api/load_run` and `/api/open`:** `/api/load_run` (lines 576–580) reads `Path(b["path"]) / "results.json"` and `/api/open` (lines 573–575) passes `b["path"]` to `os.startfile` / `open` / `xdg-open` without checking against allowed directories.
  3. **[Informational] Stack traces in HTTP 500 responses:** `do_GET` (line 515) and `do_POST` (line 602) return `"tb": traceback.format_exc()` in JSON error responses. Keep tracebacks in server logs rather than HTTP responses if hardening further.

### 3. `matscreen/app.py` — Subprocess Calls (No `shell=True` Injection)
- **Verification Status:** **Pass**
- **Observations:**
  - `run_engine_once` (lines 130–136): uses `subprocess.run(engine_cmd(*args), ...)` with a `list[str]` command and default `shell=False`.
  - `Job.start` (lines 264–266): uses `subprocess.Popen(cmd, ...)` with a `list[str]` command and default `shell=False`.
  - `open_path` (lines 426–435): uses `os.startfile(p)` on Windows and `subprocess.Popen(["open", p])` / `subprocess.Popen(["xdg-open", p])` on macOS/Linux (`shell=False`).
  - `install_packages` (lines 608–619): filters requested packages against an explicit `allowed` set (`numpy`, `scipy`, `pandas`, `scikit-learn`, `joblib`, `ase`, `pymatgen`, `spglib`, `torch`, `mace-torch`, `psutil`, `openpyxl`) and invokes `subprocess.run(cmd, ...)` with a `list[str]` and `shell=False`.
- **Finding (Low):** `/api/settings` (lines 553–570) and `/api/doctor` (lines 546–550) allow updating `SETTINGS["engine_python"]` to an arbitrary path without verifying it is a valid Python interpreter or in `find_engine_candidates()`. Acceptable for a local desktop tool, but worth noting if untrusted local callers are in scope.

### 4. `matscreen/app.py` — Import Safety (No `numpy`/`torch` in GUI)
- **Verification Status:** **Pass**
- **Observations:**
  - `matscreen/app.py` imports only stdlib modules, `matscreen` metadata/catalog/applications definitions, optional `psutil`, and lazy GUI/utility modules (`webview`, `tkinter`, `platform`, `tempfile`, `argparse`).
  - Verified directly via:
    `python -c "import sys; import matscreen.app; print('numpy_loaded:', 'numpy' in sys.modules); print('torch_loaded:', 'torch' in sys.modules)"`
    Output: `numpy_loaded: False`, `torch_loaded: False`.

### 5. `matscreen/ranking.py` — `safe_eval_formula`
- **Verification Status:** **Pass**
- **Observations:**
  - Parses expressions with `ast.parse(expr, mode="eval")` (line 354) and enforces a strict AST node whitelist in `_eval_node` (lines 240–335):
    - Allowed: `Expression`, `Constant` (`int`/`float` only, `bool` rejected), `Name` (`variables` or `pi`/`e`), `UnaryOp` (`+`, `-`, `not`), `BinOp` (`+`, `-`, `*`, `/`, `//`, `%`, `**`), `BoolOp` (`and`, `or`), `Compare` (`==`, `!=`, `<`, `<=`, `>`, `>=`), `IfExp`, and `Call` limited to `_SAFE_FUNCS` (`min`, `max`, `abs`, `sqrt`, `log`, `exp`) with no keyword arguments and no `*args`.
    - Explicitly rejects attribute access, subscripts, lambdas, comprehensions, imports, and arbitrary calls.
  - Enforces expression length `<= 2000` (line 350), exponent magnitude `<= 1000` on `ast.Pow` (lines 271–273), and finite-float validation via `_to_finite_float` on variables and final output.
- **Finding (Low):** Chained integer exponentiation (e.g., `((9**999)**999)**999`) stays within `abs(right) <= 1000` at each step while producing very large Python `int` values, which could cause CPU/memory pressure if untrusted formulas are evaluated. Converting `Pow` operands to `float` (or capping intermediate integer bit-length) would eliminate this edge case.

### 6. `matscreen/remote.py` — `shlex.quote` & Command Builders
- **Verification Status:** **Pass**
- **Observations:**
  - `_validate_no_control` (lines 22–27) rejects empty strings and `[\r\n\x00]`, preventing `#SBATCH` directive injection via newlines in `render_slurm_script`.
  - `_validate_host_or_user` (lines 30–36) rejects leading `-` (preventing SSH/SCP option injection) and whitespace.
  - `_validate_positive_int` (lines 39–42) rejects `bool` and out-of-range integers; `port` is bounded to `1..65535`.
  - `render_slurm_script` (lines 45–89) validates `job_name` against `^[A-Za-z0-9._-]+$` and quotes `python_bin` and `run_dir` with `shlex.quote(...)` (line 85).
  - `RemoteTarget.build_ssh_run_cmd` (lines 129–153) quotes `script_path`, `python_bin`, and `run_dir` with `shlex.quote(...)` and returns a `list[str]` for `shell=False` execution.
  - `build_scp_push_cmd` / `build_scp_pull_cmd` return `list[str]` arguments for `scp`.
- **Finding (Low):** `build_scp_push_cmd` and `build_scp_pull_cmd` do not reject a leading `-` on `local_dir` or insert `--` before positional `scp` arguments. Adding `"--"` before the source/destination arguments in `scp` (or rejecting leading `-` on `local_dir`) prevents flag injection if a local path begins with `-`.

### 7. `matscreen/web/js/core.js` — Frontend Shell Review
- **Verification Status:** **Pass**
- **Observations:**
  - `esc()` (line 11) escapes `&`, `<`, `>`, `"`, `'` and is consistently applied in `toast()`, `sliderHTML()` labels/options/values, and `ensureViewDOM()`.
  - `paintIcons()` (lines 52–64) only reads SVG path data from the static `ICONS` map.
- **Finding (Informational):** `kv(pairs)` (lines 66–68) interpolates keys/values directly into `<dt>`/`<dd>` without calling `esc()`, and `sliderHTML()` (line 114) interpolates `id`, `p.min`, `p.max`, `p.step`, and `v` on range inputs without `esc()`. These rely on callers/catalog metadata being trusted; escaping `id` and numeric/range attributes and documenting `kv()`'s HTML expectations would harden the helper.

---

## Verification Summary

| Check | Method | Outcome |
| --- | --- | --- |
| GUI import safety (`numpy`, `torch` absent) | Executed `python -c "import sys; import matscreen.app; ..."` | **Pass** (`numpy_loaded: False`, `torch_loaded: False`) |
| `matscreen/app.py` binding, `/api/file`, subprocesses | Manual source inspection (lines 1–692) | **Pass** for binding, subprocesses, static files; **Medium finding** on `/api/file` |
| `matscreen/ranking.py` `safe_eval_formula` | Manual source inspection (lines 1–365) | **Pass** (Low finding on chained integer `Pow`) |
| `matscreen/remote.py` `shlex.quote` & validators | Manual source inspection (lines 1–165) | **Pass** (Low finding on `scp` `--` / leading `-`) |
| `matscreen/web/js/core.js` XSS & DOM helpers | Manual source inspection (lines 1–369) | **Pass** (Informational notes on `kv()` and range attrs) |
| Automated test suite (`pytest`) | `python -m pytest -q` | **Not run** (`pytest` not installed in active Python 3.14 environment) |
