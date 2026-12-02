/* MatScreen Studio — Engine & Settings view */
"use strict";

(() => {
  const { $, esc, api, toast, registerView } = window.Core;
  const store = window.Store;

  function renderSettings() {
    const META = store.META;
    const s = META.settings;
    const c = [...new Set([s.engine_python, ...META.engine_candidates].filter(Boolean))];
    $("#eng-sel").innerHTML = c.map((x) => `<option ${x === s.engine_python ? "selected" : ""}>${esc(x)}</option>`).join("");
    $("#eng-path").value = s.engine_python || "";
    $("#set-out").value = s.output_dir;
    const sy0 = META.system || {};
    if (sy0.portable && $("#eng-hint")) {
      $("#eng-hint").innerHTML = "This copy of MatScreen Studio has its own engine built in, so nothing needs installing. " +
        "Only change this if you want to use a different Python you set up yourself.";
    }
    const sy = META.system;
    $("#sysinfo").innerHTML = [
      ["CPU", esc(sy.cpu_name)],
      ["Cores (logical / physical)", `${sy.cpu_count} / ${sy.cpu_physical ?? "?"}`],
      ["Memory", (sy.ram_total_gb ?? "?") + " GB"],
      ["Operating system", esc(sy.platform)],
      ["App version", esc(sy.version) + (sy.frozen ? " (exe)" : " (python)")],
      ["Window", sy.native_window ? "native window" : "browser"],
      ["Settings file", `<span class="mono" style="font-size:11px">${sy.os === "win32" ? "%USERPROFILE%\\.matscreen\\settings.json" : "~/.matscreen/settings.json"}</span>`],
    ].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  }

  // CPU / GPU toggle on the New Screening page: remembered between launches, GPU greyed out when absent
  let devBound = false;
  function ensureAutoDeviceOption(DOCTOR) {
    const sel = $("#p-dev");
    if (!sel) return;
    if (!devBound) {
      devBound = true;
      const saved = store.META?.settings?.ui?.device;
      if (saved) sel.value = saved;
      sel.addEventListener("change", () => {
        api("/api/settings", { ui: { device: sel.value } }).catch(() => {});
        showDeviceHint(store.DOCTOR);
      });
    }
    if (DOCTOR) {
      const gpu = sel.querySelector('option[value="cuda"]');
      gpu.disabled = !DOCTOR.cuda;
      gpu.textContent = DOCTOR.cuda ? "NVIDIA GPU" : "NVIDIA GPU (not found on this PC)";
      if (!DOCTOR.cuda && sel.value === "cuda") sel.value = "auto";
    }
    showDeviceHint(DOCTOR);
  }

  function showDeviceHint(DOCTOR) {
    const h = $("#p-dev-hint"), sel = $("#p-dev");
    if (!h || !sel) return;
    if (!DOCTOR) { h.textContent = ""; return; }
    const gpuName = DOCTOR.gpu || "NVIDIA GPU";
    if (sel.value === "cpu") h.textContent = "Runs on the processor. Works on every PC.";
    else if (DOCTOR.cuda) h.textContent = `GPU found: ${gpuName}. Very large structures still fall back to the CPU safely.`;
    else h.textContent = "No NVIDIA GPU on this PC, so the CPU will be used.";
  }

  async function checkEngine(quiet) {
    ensureAutoDeviceOption();
    $("#engine-foot").textContent = "engine: checking…";
    try {
      const DOCTOR = await api("/api/doctor", { engine_python: $("#eng-path").value || store.META.settings.engine_python });
      store.DOCTOR = DOCTOR;
      ensureAutoDeviceOption(DOCTOR);
      const pkgs = DOCTOR.packages || {};
      const miss = Object.entries(pkgs).filter(([, v]) => !v).map(([k]) => k);
      const core = ["numpy", "sklearn", "pymatgen", "ase", "spglib"].filter((k) => !pkgs[k]);
      const vramTxt = DOCTOR.cuda && DOCTOR.cuda_vram_gb != null ? ` (${esc(String(DOCTOR.cuda_vram_gb))} GB VRAM)` : "";
      const gpuTxt = DOCTOR.cuda ? `${DOCTOR.gpu || "CUDA GPU"}${vramTxt}` : (DOCTOR.gpu || "not available - CPU will be used");
      const hasCueq = Boolean(DOCTOR.cuequivariance || pkgs.cuequivariance_torch);
      const cueqVer = pkgs.cuequivariance_torch;
      const cueqTxt = hasCueq
        ? `enabled${cueqVer && cueqVer !== "installed" ? ` (${cueqVer})` : ""}`
        : "not installed (standard PyTorch kernels)";
      $("#engine-foot").innerHTML = core.length
        ? `<span class="bad">engine: missing ${core.join(", ")}</span>`
        : `<span class="ok">●</span> engine ready · Python ${esc(DOCTOR.python)}${pkgs.mace ? " · MACE" : ""}${DOCTOR.cuda ? ` · GPU${vramTxt}` : ""}`;
      $("#eng-out").innerHTML = `<div class="hint" style="margin-bottom:6px">${esc(DOCTOR.executable)} · ${esc(DOCTOR.platform)}</div>` +
        Object.entries(pkgs).map(([k, v]) => `<div class="pkg"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span><span>${k}</span><span class="mono">${esc(v || "not installed")}</span></div>`).join("") +
        `<div class="pkg"><span class="${DOCTOR.cuda ? "ok" : "faint"}">${DOCTOR.cuda ? "✓" : "–"}</span><span>GPU (CUDA)</span><span>${esc(gpuTxt)}</span></div>` +
        `<div class="pkg"><span class="${hasCueq ? "ok" : "faint"}">${hasCueq ? "✓" : "–"}</span><span>cuequivariance</span><span>${esc(cueqTxt)}</span></div>`;
      $("#eng-install").disabled = !miss.length;
      $("#eng-install").dataset.pk = miss.join(",");
      if (!quiet) toast("Engine checked", miss.length ? "missing: " + miss.join(", ") : "all packages present", miss.length ? "warn" : "ok");
      store.emit("doctor:updated", DOCTOR);
    } catch (e) {
      $("#engine-foot").innerHTML = `<span class="bad">engine not working</span> – see Settings`;
      $("#eng-out").innerHTML = `<div class="err-item"><b>The engine could not be started.</b><pre>${esc(e.message)}</pre><div class="hint">Pick another Python above${store.META.system?.portable ? ", or choose the one inside the app folder (engine)" : ", or run setup_engine.ps1 to create one"}.</div></div>`;
      if (!quiet) toast("Engine problem", e.message.slice(0, 160), "error", 9000);
    }
  }

  store.on("engine:check", (opt) => checkEngine(opt?.quiet ?? true));

  registerView({
    id: "settings",
    label: "Engine & Settings",
    icon: "gear",
    group: "SYSTEM",
    render() {
      renderSettings();
      $("#eng-check").onclick = () => checkEngine(false);
      $("#eng-sel").onchange = () => { $("#eng-path").value = $("#eng-sel").value; };
      $("#eng-install").onclick = async () => {
        const pk = $("#eng-install").dataset.pk.split(",").map((p) => ({ sklearn: "scikit-learn", mace: "mace-torch" }[p] || p));
        if (!confirm("Install into the engine Python with pip?\n\n" + pk.join(" ") + "\n\nThis downloads packages from the internet (PyTorch is ~200 MB) and can take several minutes.")) return;
        toast("Installing…", pk.join(", "), "info", 15000);
        try {
          const r = await api("/api/install", { packages: pk });
          toast(r.ok ? "Installed" : "Installation failed", r.ok ? "" : (r.out || "").slice(-200), r.ok ? "ok" : "error", 10000);
          checkEngine(true);
        } catch (e) {
          toast("Installation failed", e.message, "error");
        }
      };
      $("#set-save").onclick = async () => {
        const theme = $("#theme-seg .on")?.dataset.v || "auto";
        store.META.settings = await api("/api/settings", {
          engine_python: $("#eng-path").value,
          output_dir: $("#set-out").value,
          theme,
        });
        toast("Preferences saved", "", "ok");
        store.emit("settings:updated", store.META.settings);
        checkEngine(true);
      };
    },
  });

})();
