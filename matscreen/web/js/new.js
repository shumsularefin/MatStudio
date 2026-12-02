/* MatScreen Studio — New Screening view */
"use strict";

(() => {
  const { $, $$, esc, fmtTime, api, toast, sliderHTML, bindSliders, registerView } = window.Core;
  const store = window.Store;

  const ELEMENT_GROUPS = {
    "Lanthanides": "La,Ce,Pr,Nd,Sm,Eu,Gd,Tb,Dy,Ho,Er,Tm,Yb,Lu",
    "Alkaline earth": "Mg,Ca,Sr,Ba",
    "Alkali": "Li,Na,K,Rb,Cs",
    "3d metals": "Sc,Ti,V,Cr,Mn,Fe,Co,Ni,Cu,Zn",
    "4d metals": "Y,Zr,Nb,Mo,Ru,Rh,Pd,Ag,Cd",
    "5d metals": "Hf,Ta,W,Re,Os,Ir,Pt,Au",
    "p-block metals": "Al,Ga,In,Sn,Pb,Bi,Sb,Ge",
    "Halogens": "F,Cl,Br,I",
    "Chalcogens": "O,S,Se,Te",
  };
  const SPEED = {
    "mace-mp-0-small": 0.0075,
    "mace-mp-0-medium": 0.016,
    "mace-mpa-0-medium": 0.03,
    "mace-omat-0-medium": 0.03,
    "mace-mp-0-large": 0.05,
  };
  const STATIC_TIPS = {
    "p-fmax": "Stop relaxing when the largest force on any atom falls below this threshold (smaller = tighter, slower).",
    "p-steps": "Maximum number of geometry optimisation steps per structure.",
    "p-opt": "Optimisation algorithm used to move atoms toward lower energy.",
    "p-sym": "Preserve crystal space-group symmetry during relaxation.",
    "p-cell": "Allow unit-cell lattice vectors and angles to relax along with atomic positions.",
    "p-rattle": "Slightly displace atoms and re-relax to check if the crystal stays in its minimum.",
    "p-eos": "Fit an energy-volume curve to compute the bulk modulus B (GPa).",
    "p-eosn": "Number of volume points and fractional strain range for the E-V curve.",
    "p-eosr": "Relax atomic positions at each strained volume (more accurate, slower).",
    "p-md": "Run a short molecular dynamics trajectory to test thermal stability.",
    "p-mdT": "Target temperature (Kelvin) for the molecular dynamics test.",
    "p-mdn": "Number of 2 fs molecular dynamics steps.",
    "p-dev": "Automatic uses an NVIDIA GPU when this PC has one, otherwise the CPU. Results are the same either way; the GPU is just faster.",
    "p-dtype": "float64 is recommended for accurate forces/relaxations; float32 is ~2x faster.",
    "p-thr": "Number of CPU threads used by PyTorch/OMP.",
    "export-top": "Write VASP POSCAR files for the top-N ranked candidates.",
    "max-items": "Limit how many inputs to screen (0 means screen all).",
  };

  let lastSiteInput = null;

  function applyStaticTooltips(root) {
    Object.entries(STATIC_TIPS).forEach(([id, tip]) => {
      const el = $("#" + id, root);
      if (!el) return;
      const field = el.closest(".field") || el.closest(".switch");
      const lbl = field?.tagName === "LABEL" ? field : field?.querySelector("label");
      if (lbl && !lbl.title) lbl.title = tip;
      if (!el.title) el.title = tip;
    });
  }

  function getPluginsList() {
    const raw = store.META?.plugins;
    if (!raw) return [];
    if (Array.isArray(raw)) return raw;
    return Object.entries(raw).map(([id, p]) => ({ id, ...p }));
  }

  function renderPlugins() {
    const plugins = getPluginsList();
    let box = $("#plugin-params");
    if (!box) {
      const customField = $("#custom-chips")?.closest(".field");
      if (!customField) return;
      box = document.createElement("div");
      box.id = "plugin-params";
      box.className = "stack";
      customField.parentNode.insertBefore(box, customField);
    }
    if (!plugins.length) {
      box.innerHTML = "";
      box.classList.add("hidden");
      return;
    }
    box.classList.remove("hidden");
    const F = store.form;
    box.innerHTML = `<div class="field"><label>Property plugins</label></div>` + plugins.map((pl) => {
      const pid = pl.id;
      const st = (F.plugins[pid] ||= { enabled: (pl.default_in_tiers || []).includes(F.tier) });
      const ps = Object.entries(pl.params || {});
      const tip = pl.desc || pl.help || pl.label || pid;
      return `<div class="card-2" style="background:var(--card-2);border:1px solid var(--line);border-radius:12px;padding:10px 14px">
        <div class="row" style="margin-bottom:${ps.length && st.enabled ? "8px" : "0"}">
          <label class="switch" title="${esc(tip)}"><input type="checkbox" data-pl-en="${esc(pid)}" ${st.enabled ? "checked" : ""}><i></i><b>${esc(pl.label || pl.name || pid)}</b></label>
          ${pl.group ? `<span class="tag sec">${esc(pl.group)}</span>` : ""}
          ${pl.desc ? `<span class="hint">${esc(pl.desc)}</span>` : ""}
        </div>
        ${ps.length && st.enabled ? `<div class="grid3">${ps.map(([pk, p]) => sliderHTML(`pl-${pid}-${pk}`, p, st[pk])).join("")}</div>` : ""}
      </div>`;
    }).join("");

    $$("#plugin-params [data-pl-en]").forEach((cb) => {
      cb.onchange = () => {
        const pid = cb.dataset.plEn;
        F.plugins[pid] ||= {};
        F.plugins[pid].enabled = cb.checked;
        F.plugins[pid]._manual = true;
        renderPlugins();
        updateSummary();
      };
    });
    bindSliders("#plugin-params", (id, v) => {
      const rest = id.slice(3);
      const sep = rest.indexOf("-");
      if (sep < 0) return;
      const pid = rest.slice(0, sep);
      const pk = rest.slice(sep + 1);
      F.plugins[pid] ||= {};
      F.plugins[pid][pk] = v;
      updateSummary();
    });
  }

  function renderApps() {
    const META = store.META;
    const F = store.form;
    const groups = {};
    Object.entries(META.applications).forEach(([k, a]) => (groups[a.group] ||= []).push([k, a]));
    $("#apps").innerHTML = Object.entries(groups).map(([g, list]) => `<div class="group-h">${esc(g)}</div><div class="tiles">` +
      list.map(([k, a]) => {
        const i = F.apps.indexOf(k);
        return `<div class="tile ${i >= 0 ? "on" : ""}" data-app="${k}">${i === 0 ? '<span class="tag">ranking</span>' : i > 0 ? '<span class="tag sec">+' + i + "</span>" : ""}
        <div class="ti">${esc(a.icon)}</div><b>${esc(a.name)}</b><p>${esc(a.desc)}</p></div>`;
      }).join("") + "</div>").join("");
    $$("#apps .tile").forEach((t) => (t.onclick = () => {
      const k = t.dataset.app;
      F.apps = F.apps.includes(k) ? F.apps.filter((x) => x !== k) : [...F.apps, k];
      if (!F.apps.length) F.apps = ["classify"];
      renderApps();
      updateSummary();
    }));

    $("#app-params").innerHTML = F.apps.map((k) => {
      const a = META.applications[k];
      const ps = Object.entries(a.params || {});
      const tps = Object.entries(a.text_params || {});
      if (!ps.length && !tps.length) return "";
      F.appParams[k] ||= {};
      return `<div class="card-2" style="background:var(--card-2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px">
        <h3 style="margin-bottom:8px">${esc(a.icon)} ${esc(a.name)} — parameters</h3><div class="grid3">` +
        ps.map(([pk, p]) => sliderHTML(`ap-${k}-${pk}`, p, F.appParams[k][pk])).join("") +
        tps.map(([pk, lbl]) => `<div class="field"><label title="${esc(lbl)}">${esc(lbl)} <span class="faint" title="${esc(lbl)}" style="cursor:help">ⓘ</span></label><input class="input" data-tp="${k}|${pk}" value="${esc(F.appParams[k][pk] || "")}"></div>`).join("") + "</div></div>";
    }).join("");
    bindSliders("#app-params", (id, v) => {
      const [, k, pk] = id.split("-");
      F.appParams[k][pk] = v;
    });
    $$("#app-params [data-tp]").forEach((i) => (i.oninput = () => {
      const [k, pk] = i.dataset.tp.split("|");
      F.appParams[k][pk] = i.value;
    }));
  }

  function renderGlobal() {
    $("#global-params").innerHTML = Object.entries(store.META.global_params)
      .map(([k, p]) => sliderHTML(`gp-${k}`, p, store.form.global[k])).join("");
    bindSliders("#global-params", (id, v) => { store.form.global[id.slice(3)] = v; });
  }

  function renderTiers() {
    const META = store.META;
    const F = store.form;
    const order = Object.keys(META.tiers);
    $("#tiers").innerHTML = order.map((k, i) => {
      const t = META.tiers[k];
      return `<div class="tile ${k === F.tier ? "on" : ""}" data-tier="${k}"><b>${esc(t.label)}</b>
        <div class="hint" style="margin-top:2px">${esc(t.badge)}</div><p>${esc(t.desc)}</p>
        <div class="tier-gauge">${order.map((_, j) => `<span class="${j <= i ? "f" : ""}"></span>`).join("")}</div></div>`;
    }).join("");
    $$("#tiers .tile").forEach((t) => (t.onclick = () => {
      F.tier = t.dataset.tier;
      F.models = null;
      renderTiers();
      applyTierDefaults();
      updateSummary();
    }));
    const mods = F.models || META.tiers[F.tier].models;
    $("#model-chips").innerHTML = Object.entries(META.models).map(([k, m]) =>
      `<span class="chip ${mods.includes(k) ? "on" : ""}" data-m="${k}" title="${esc(m.trained_on)}">${esc(m.label)}${m.download ? " ⤓" : ""}</span>`).join("") +
      `<span class="hint">${mods.length ? "" : "none: composition model only"}</span>`;
    $$("#model-chips .chip").forEach((c) => (c.onclick = () => {
      const cur = [...(F.models || META.tiers[F.tier].models)];
      const k = c.dataset.m;
      F.models = cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k];
      renderTiers();
      updateSummary();
    }));
  }

  function applyTierDefaults() {
    const F = store.form;
    const t = store.META.tiers[F.tier];
    $("#p-fmax").value = t.fmax;
    $("#p-steps").value = t.steps || 300;
    $("#p-eos").checked = t.eos;
    $("#p-rattle").checked = t.rattle;
    $("#p-md").checked = t.md;
    $("#p-eosr").checked = F.tier === "heavy" || F.tier === "ensemble";
    $("#adv-calc").style.opacity = F.tier === "lite" && !(F.models && F.models.length) ? 0.55 : 1;
    getPluginsList().forEach((pl) => {
      const st = (F.plugins[pl.id] ||= {});
      if (!st._manual) st.enabled = (pl.default_in_tiers || []).includes(F.tier);
    });
    renderPlugins();
  }

  function siteKeys() {
    return [...new Set(($("#gen-template").value.match(/\{(\w+)\}/g) || []).map((s) => s.slice(1, -1)))];
  }

  function renderGenSites() {
    const keys = siteKeys();
    const defaults = { A: "La,Pr,Nd,Sm,Gd", B: "Ni,Cu,Co", C: "Fe,Mo,W", X: "Cl,Br,I", M: "Mo,W,Nb,Ta" };
    const F = store.form;
    $("#gen-sites").innerHTML = keys.map((k) => `<div class="field"><label>Site <code>{${k}}</code> elements</label>
      <input class="input mono" data-site="${k}" value="${esc(F.sites[k] ?? defaults[k] ?? "")}"></div>`).join("") || '<span class="hint">no {sites} in template</span>';
    $$("#gen-sites input").forEach((i) => {
      F.sites[i.dataset.site] = i.value;
      i.onfocus = () => (lastSiteInput = i);
      i.oninput = () => { F.sites[i.dataset.site] = i.value; F.scan = null; updateSummary(); };
    });
  }

  function renderCustomChips(ms) {
    const F = store.form;
    $("#custom-chips").innerHTML = ms.length
      ? ms.map((m) => `<span class="chip ${F.custom.some((c) => c.name === m.name) ? "on" : ""}" data-n="${esc(m.name)}" data-p="${esc(m.path)}">${esc(m.name)}</span>`).join("")
      : '<span class="hint">none trained yet (Model Lab)</span>';
    $$("#custom-chips .chip").forEach((c) => (c.onclick = () => {
      const on = F.custom.some((x) => x.name === c.dataset.n);
      F.custom = on ? F.custom.filter((x) => x.name !== c.dataset.n) : [...F.custom, { name: c.dataset.n, path: c.dataset.p }];
      c.classList.toggle("on", !on);
    }));
  }

  function renderStatic() {
    const META = store.META;
    const F = store.form;
    $("#family").innerHTML = Object.entries(META.families).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    $("#poly-chips").innerHTML = META.tilts.map((t) => `<span class="chip ${F.polymorphs.includes(t) ? "on" : ""}" data-t="${t}" title="${esc(META.tilt_glazer[t])}">${t} <span class="faint" style="margin-left:4px;font-size:11px">${esc(META.tilt_glazer[t])}</span></span>`).join("");
    $$("#poly-chips .chip").forEach((c) => (c.onclick = () => {
      const t = c.dataset.t;
      F.polymorphs = F.polymorphs.includes(t) ? F.polymorphs.filter((x) => x !== t) : [...F.polymorphs, t];
      if (!F.polymorphs.length) F.polymorphs = ["Pnma"];
      renderStatic();
      updateSummary();
    }));
    renderApps();
    renderTiers();
    renderGlobal();
    renderPlugins();
    renderGenSites();
    $("#gen-groups").innerHTML = Object.keys(ELEMENT_GROUPS).map((g) => `<span class="chip add" data-g="${g}">+ ${g}</span>`).join("");
    $$("#gen-groups .chip").forEach((c) => (c.onclick = () => {
      const inp = lastSiteInput || $("#gen-sites input");
      if (!inp) return;
      const cur = inp.value.split(",").map((s) => s.trim()).filter(Boolean);
      ELEMENT_GROUPS[c.dataset.g].split(",").forEach((e) => { if (!cur.includes(e)) cur.push(e); });
      inp.value = cur.join(",");
      inp.dispatchEvent(new Event("input"));
    }));
    const n = META.system.cpu_count || 4;
    $("#p-thr").max = n;
    $("#p-thr").value = n;
    $("#p-thr-v").textContent = n;
  }

  function collectConfig() {
    const META = store.META;
    const F = store.form;
    const models = F.models || META.tiers[F.tier].models;
    const cfg = {
      run_name: $("#run-name").value || "screening",
      output_dir: $("#out-dir").value,
      source: F.source,
      tier: F.tier,
      models,
      applications: F.apps,
      app_params: F.appParams,
      global_params: F.global,
      family: $("#family").value,
      auto_2d: $("#auto2d").checked,
      build_perovskites: $("#build-pv").checked,
      polymorphs: F.polymorphs,
      fmax: +$("#p-fmax").value,
      steps: +$("#p-steps").value,
      optimizer: $("#p-opt").value,
      keep_symmetry: $("#p-sym").checked,
      relax_cell: $("#p-cell").checked,
      rattle: $("#p-rattle").checked,
      eos: $("#p-eos").checked,
      eos_points: +$("#p-eosn").value,
      eos_strain: +$("#p-eoss").value,
      eos_relax: $("#p-eosr").checked,
      md: $("#p-md").checked,
      md_T: +$("#p-mdT").value,
      md_steps: +$("#p-mdn").value,
      device: $("#p-dev").value,
      dtype: $("#p-dtype").value,
      threads: +$("#p-thr").value,
      export_top: +$("#export-top").value,
      max_items: +$("#max-items").value,
      custom_models: F.custom,
    };
    if (getPluginsList().length) cfg.plugins = F.plugins;
    if (F.source === "structures") Object.assign(cfg, { input_path: $("#in-path").value.trim(), recursive: $("#in-recursive").checked, pattern: $("#in-pattern").value });
    if (F.source === "formulas") Object.assign(cfg, { input_path: $("#in-ffile").value.trim(), formula_column: $("#in-fcol").value.trim(), formula_text: $("#in-ftext").value });
    if (F.source === "generator") Object.assign(cfg, { template: $("#gen-template").value, sites: F.sites, charge_balanced_only: $("#gen-cb").checked });
    return cfg;
  }

  function estimate(cfg) {
    const F = store.form;
    if (!F.scan) return null;
    let t = 0;
    const steps = Math.min(cfg.steps, 60);
    F.scan.items.forEach((it) => {
      t += 0.05;
      const n = it.natoms || (it.kind === "formula" && cfg.build_perovskites && /Perovskite ABX3/.test(it.family || "") ? 40 : 0);
      if (!n || !cfg.models.length) return;
      const npoly = it.kind === "formula" ? cfg.polymorphs.length : 1;
      cfg.models.forEach((m, k) => {
        const s = (SPEED[m] || 0.03) * n;
        t += s * steps * (k === 0 ? npoly : 1) + 6;
        if (cfg.eos) t += s * cfg.eos_points * (cfg.eos_relax ? 40 : 1);
        if (cfg.rattle) t += s * steps * 1.5;
        if (cfg.md && k === 0) t += s * cfg.md_steps * 0.6;
      });
    });
    return t * (F.scan.n / Math.max(1, F.scan.items.length)) * (12 / Math.max(1, cfg.threads)) ** 0.6;
  }

  function updateSummary() {
    const META = store.META;
    const F = store.form;
    if (!META) return;
    const c = collectConfig();
    const src = { structures: "Structure files", formulas: "Formula list", generator: "Generator" }[c.source];
    const apps = c.applications.map((a) => META.applications[a].name);
    const est = estimate(c);
    const rows = [
      ["Input", `${src}${F.scan ? ` · <b>${F.scan.n}</b> items` : ' · <span class="faint">not previewed</span>'}`],
      ["Class", esc(META.families[c.family])],
      ["Ranking", esc(apps[0]) + (apps.length > 1 ? ` <span class="faint">+${apps.length - 1} more</span>` : "")],
      ["Level", `<b>${esc(META.tiers[c.tier].label)}</b>`],
      ["Models", c.models.length ? c.models.map((m) => esc(META.models[m].label)).join("<br>") : "Lite composition model"],
      ["Extras", [c.models.length && c.eos ? "bulk modulus" : "", c.models.length && c.rattle ? "stability test" : "", c.models.length && c.md ? `MD ${c.md_T} K` : ""].filter(Boolean).join(", ") || "–"],
      ["Estimate", est === null ? '<span class="faint">preview inputs first</span>' : `≈ <b>${fmtTime(est)}</b>`],
      ["Output", `<span class="mono" style="font-size:11px">${esc(c.output_dir)}</span>`],
    ];
    $("#summary").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
    const get = [
      "Metal / semiconductor / insulator call + band gap (±uncertainty) for every material",
      "Structure-family detection, tolerance factors (perovskites), band-edge positions, SQ limit",
      c.applications[0] !== "classify" ? `A 0–100 score for “${apps[0]}” with the reasons behind it` : "",
      c.models.length ? "ML-relaxed structures (CIF) with lattice, density, space group, energy" : "",
      c.models.length && c.eos ? "Bulk modulus from an energy–volume curve" : "",
      c.models.length && c.rattle ? "Symmetry-breaking stability check" : "",
      c.models.length > 1 ? "Model-to-model uncertainty (volume / B spread)" : "",
      "results.csv + HTML report + VASP POSCARs of the best candidates",
    ].filter(Boolean);
    $("#you-get").innerHTML = get.map((g) => `<li>${esc(g)}</li>`).join("");
  }

  async function scan() {
    const c = collectConfig();
    if (c.source === "structures" && !c.input_path) return toast("Choose an input folder first", "", "warn");
    $("#scan-info").textContent = "reading inputs…";
    $("#scan-btn").disabled = true;
    try {
      const r = await api("/api/scan", c);
      if (!r.ok) throw new Error(r.error);
      store.form.scan = r;
      const bad = r.items.filter((i) => i.error).length;
      $("#scan-info").innerHTML = `<b>${r.n}</b> items found${bad ? ` · <span class="bad">${bad} unreadable</span>` : ""}${r.n > r.items.length ? ` · showing first ${r.items.length}` : ""}`;
      $("#scan-out").classList.remove("hidden");
      $("#scan-out").innerHTML = `<div class="tbl-wrap" style="max-height:260px;min-height:0"><table class="tbl"><thead><tr><th>#</th><th>Name</th><th>Formula</th><th class="num">Atoms</th><th>Detected family</th><th></th></tr></thead><tbody>` +
        r.items.map((i, k) => `<tr><td class="faint">${k + 1}</td><td class="nm">${esc(i.name)}</td><td class="mono">${esc(i.formula || "")}</td><td class="num">${i.natoms ?? "–"}</td><td>${esc(i.family || "")}</td><td>${i.error ? `<span class="pill error" title="${esc(i.error)}">unreadable</span>` : ""}</td></tr>`).join("") + "</tbody></table></div>";
    } catch (e) {
      $("#scan-info").innerHTML = `<span class="bad">${esc(e.message)}</span>`;
      store.form.scan = null;
    } finally {
      $("#scan-btn").disabled = false;
      updateSummary();
    }
  }

  async function startRun() {
    const c = collectConfig();
    const F = store.form;
    if (c.source === "structures" && !c.input_path) return toast("No input", "Choose a folder or file with structures (step 1).", "warn");
    if (c.source === "formulas" && !c.input_path && !c.formula_text.trim()) return toast("No input", "Choose a file or paste formulas (step 1).", "warn");
    try {
      localStorage.setItem("lastcfg", JSON.stringify({ c, F: { ...F, scan: null } }));
    } catch (e) { }
    try {
      const r = await api("/api/run", { kind: "screen", ...c });
      toast("Screening started", r.run_dir, "info");
      store.RES = { rows: [], cfg: c, runDir: r.run_dir, status: "running", live: true };
      store.emit("results:update", store.RES);
      store.emit("nav:go", "monitor");
    } catch (e) {
      toast("Could not start", e.message, "error", 8000);
    }
  }

  function restoreConfig(s) {
    const c = s.c;
    Object.assign(store.form, s.F || {});
    store.form.scan = null;
    $$("#src-seg button").find((b) => b.dataset.v === c.source)?.click();
    const set = (id, v) => { if (v !== undefined && $("#" + id)) $("#" + id).value = v; };
    const chk = (id, v) => { if (v !== undefined && $("#" + id)) $("#" + id).checked = !!v; };
    set("in-path", c.source === "structures" ? c.input_path : "");
    chk("in-recursive", c.recursive);
    set("in-pattern", c.pattern);
    set("in-ffile", c.source === "formulas" ? c.input_path : "");
    set("in-fcol", c.formula_column);
    set("in-ftext", c.formula_text);
    if (c.template) {
      set("gen-template", c.template);
      $("#gen-preset").value = [...$("#gen-preset").options].some((o) => o.value === c.template) ? c.template : "custom";
    }
    set("family", c.family);
    chk("auto2d", c.auto_2d);
    chk("build-pv", c.build_perovskites);
    set("p-fmax", c.fmax);
    set("p-steps", c.steps);
    set("p-opt", c.optimizer);
    chk("p-sym", c.keep_symmetry);
    chk("p-cell", c.relax_cell);
    chk("p-rattle", c.rattle);
    chk("p-eos", c.eos);
    set("p-eosn", c.eos_points);
    set("p-eoss", c.eos_strain);
    chk("p-eosr", c.eos_relax);
    chk("p-md", c.md);
    set("p-mdT", c.md_T);
    set("p-mdn", c.md_steps);
    set("p-dev", c.device);
    set("p-dtype", c.dtype);
    set("p-thr", c.threads);
    set("out-dir", c.output_dir);
    set("run-name", c.run_name);
    set("export-top", c.export_top);
    set("max-items", c.max_items);
    $("#p-thr-v").textContent = $("#p-thr").value;
    renderStatic();
    updateSummary();
  }

  function bindEvents(root) {
    $("#gen-preset").onchange = () => {
      const v = $("#gen-preset").value;
      if (v !== "custom") $("#gen-template").value = v;
      renderGenSites();
      store.form.scan = null;
      updateSummary();
    };
    $("#gen-template").oninput = () => {
      $("#gen-preset").value = "custom";
      renderGenSites();
      store.form.scan = null;
      updateSummary();
    };
    $$("#src-seg button").forEach((b) => (b.onclick = () => {
      store.form.source = b.dataset.v;
      store.form.scan = null;
      $$("#src-seg button").forEach((x) => x.classList.toggle("on", x === b));
      ["structures", "formulas", "generator"].forEach((s) => $("#src-" + s).classList.toggle("hidden", s !== store.form.source));
      $("#scan-out").classList.add("hidden");
      $("#scan-info").textContent = "";
      updateSummary();
    }));
    ["in-path", "in-pattern", "in-ffile", "in-ftext", "out-dir", "run-name", "family"].forEach((id) =>
      $("#" + id).addEventListener("input", () => { if (id.startsWith("in-")) store.form.scan = null; updateSummary(); })
    );
    $("#family").addEventListener("change", updateSummary);
    $("#p-thr").oninput = () => ($("#p-thr-v").textContent = $("#p-thr").value);
    ["p-eos", "p-rattle", "p-md", "p-fmax", "p-steps"].forEach((id) => $("#" + id).addEventListener("change", updateSummary));

    $("#scan-btn").onclick = scan;
    $("#run-btn").onclick = startRun;

    $("#try-examples").onclick = (e) => {
      e.preventDefault();
      const ex = (store.META.settings.app_root || "") + "\\examples\\structures";
      $$("#src-seg button")[0].click();
      $("#in-path").value = store.META.examples || ex;
      updateSummary();
      scan();
    };
    $("#ex-formulas").onclick = (e) => {
      e.preventDefault();
      $("#in-ffile").value = (store.META.examples || "").replace(/structures$/, "formulas.csv");
      store.form.scan = null;
      updateSummary();
    };
    $("#load-preset").onclick = () => {
      try {
        const s = JSON.parse(localStorage.getItem("lastcfg"));
        if (!s) return toast("No previous settings stored yet", "", "warn");
        restoreConfig(s);
        toast("Settings of the last run restored", "", "ok");
      } catch (e) {
        toast("Could not restore", e.message, "error");
      }
    };
    $("#save-preset").onclick = () => {
      try {
        localStorage.setItem("lastcfg", JSON.stringify({ c: collectConfig(), F: { ...store.form, scan: null } }));
        toast("Settings saved", "Restore them later with “Load settings…”", "ok");
      } catch (e) { }
    };

    applyStaticTooltips(root);
  }

  store.on("new:start", startRun);
  store.on("custom_models:loaded", (ms) => renderCustomChips(ms || []));
  store.on("settings:updated", (settings) => {
    if ($("#out-dir") && settings?.output_dir) {
      $("#out-dir").value = settings.output_dir;
      updateSummary();
    }
  });

  registerView({
    id: "new",
    label: "New Screening",
    icon: "plus",
    group: "WORKSPACE",
    render(root) {
      $("#out-dir").value = store.META.settings.output_dir;
      $("#welcome-out").textContent = store.META.settings.output_dir;
      bindEvents(root);
      renderStatic();
      applyTierDefaults();
      updateSummary();
    },
  });
})();
