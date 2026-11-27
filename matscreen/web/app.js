/* MatScreen Studio front-end (no external libraries — works fully offline) */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtNum = (v, d = 3) => (v === null || v === undefined || v === "" || Number.isNaN(v)) ? "–" : (typeof v === "number" ? (Math.abs(v) >= 1000 ? v.toFixed(0) : +v.toFixed(d)) : v);
function fmtTime(s) {
  if (s === null || s === undefined || !isFinite(s)) return "–";
  s = Math.max(0, Math.round(s));
  if (s < 60) return s + " s";
  if (s < 3600) return Math.floor(s / 60) + " min " + String(s % 60).padStart(2, "0") + " s";
  return Math.floor(s / 3600) + " h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0") + " min";
}
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({ error: "bad response" }));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(title, msg = "", kind = "info", ms = 5000) {
  const ic = { info: "✻", ok: "✓", warn: "!", error: "✗" }[kind] || "✻";
  const col = { info: "var(--accent)", ok: "var(--green)", warn: "var(--amber)", error: "var(--red)" }[kind];
  const el = document.createElement("div");
  el.className = "toast";
  el.innerHTML = `<span class="ic" style="color:${col}">${ic}</span><div><b>${esc(title)}</b><span class="muted">${esc(msg)}</span></div>`;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), ms);
}
const ICONS = {
  plus: "M12 5v14M5 12h14", pulse: "M3 12h4l3-8 4 16 3-8h4", table: "M3 5h18v14H3zM3 10h18M9 10v9",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2", flask: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M7.5 15h9",
  cube: "M12 2l9 5v10l-9 5-9-5V7zM12 12l9-5M12 12v10M12 12L3 7", alert: "M12 3l10 18H2zM12 10v4M12 17.5v.5",
  gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1",
  book: "M4 5h6a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H4zM20 5h-6a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z", folder: "M3 6h6l2 2h10v11H3z",
  save: "M5 3h11l3 3v15H5zM8 3v5h7V3M8 21v-7h8v7", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
  play: "M7 4l13 8-13 8z", pause: "M8 5v14M16 5v14", stop: "M6 6h12v12H6z", doc: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h6",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5",
  moon: "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z",
};
function paintIcons(root = document) {
  $$("svg[data-i]", root).forEach((s) => {
    const d = ICONS[s.dataset.i]; if (!d) return;
    s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("fill", s.dataset.i === "play" ? "currentColor" : "none");
    s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "1.8"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round");
    s.innerHTML = `<path d="${d}"/>`;
  });
}

// ------------------------------------------------------------------ state
let META = null;
const F = {   // form state not stored in inputs
  source: "structures", apps: ["solar"], tier: "small", models: null, polymorphs: ["Pnma"], sites: { A: "La,Pr,Nd,Sm,Gd", B: "Ni,Cu,Co" },
  appParams: {}, global: {}, custom: [], scan: null, labAlg: "random_forest",
};
const P = { log: 0, res: 0, err: 0, runDir: null, kind: null, logs: [], errors: [], state: "idle", lastState: null, busy: false, opt: [], hist: [] };
let RES = { rows: [], cfg: null, runDir: null, status: null, live: false };
const ELEMENT_GROUPS = {
  "Lanthanides": "La,Ce,Pr,Nd,Sm,Eu,Gd,Tb,Dy,Ho,Er,Tm,Yb,Lu", "Alkaline earth": "Mg,Ca,Sr,Ba", "Alkali": "Li,Na,K,Rb,Cs",
  "3d metals": "Sc,Ti,V,Cr,Mn,Fe,Co,Ni,Cu,Zn", "4d metals": "Y,Zr,Nb,Mo,Ru,Rh,Pd,Ag,Cd", "5d metals": "Hf,Ta,W,Re,Os,Ir,Pt,Au",
  "p-block metals": "Al,Ga,In,Sn,Pb,Bi,Sb,Ge", "Halogens": "F,Cl,Br,I", "Chalcogens": "O,S,Se,Te",
};
let lastSiteInput = null;

// ------------------------------------------------------------------ navigation
function go(view) {
  $$(".nav").forEach((n) => n.classList.toggle("active", n.dataset.view === view));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "v-" + view));
  $("#content").scrollTop = 0;
  if (view === "history") loadHistory();
  if (view === "models") renderModels();
  if (view === "lab") loadCustomModels();
  if (view === "monitor") setTimeout(drawCharts, 30);
}
document.addEventListener("click", (e) => {
  const n = e.target.closest(".nav"); if (n) go(n.dataset.view);
  const g = e.target.closest("[data-goto]"); if (g) { e.preventDefault(); go(g.dataset.goto); }
  const w = e.target.closest("[data-win]"); if (w) api("/api/window", { action: w.dataset.win });
  const p = e.target.closest("[data-pick]");
  if (p) {
    const t = $("#" + p.dataset.target);
    api("/api/pick", { kind: p.dataset.pick, start: t.value }).then((r) => { if (r.path) { t.value = r.path; t.dispatchEvent(new Event("input")); } });
  }
});

// ------------------------------------------------------------------ theme
function applyTheme(t) {
  if (t === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.dataset.theme = t;
  const dark = t === "dark" || (t === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  $("#theme-btn").innerHTML = `<svg data-i="${dark ? "sun" : "moon"}" style="width:16px;height:16px"></svg>`;
  paintIcons($("#theme-btn"));
  $$("#theme-seg button").forEach((b) => b.classList.toggle("on", b.dataset.v === t));
  try { localStorage.setItem("theme", t); } catch (e) { }
  setTimeout(drawCharts, 20);
}
$("#theme-btn").onclick = () => {
  const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  applyTheme(cur === "dark" ? "light" : "dark");
};
$$("#theme-seg button").forEach((b) => (b.onclick = () => applyTheme(b.dataset.v)));

// ------------------------------------------------------------------ build dynamic form parts
function renderStatic() {
  // families
  $("#family").innerHTML = Object.entries(META.families).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
  // tilt chips
  $("#poly-chips").innerHTML = META.tilts.map((t) => `<span class="chip ${F.polymorphs.includes(t) ? "on" : ""}" data-t="${t}" title="${esc(META.tilt_glazer[t])}">${t} <span class="faint" style="margin-left:4px;font-size:11px">${esc(META.tilt_glazer[t])}</span></span>`).join("");
  $$("#poly-chips .chip").forEach((c) => (c.onclick = () => {
    const t = c.dataset.t;
    F.polymorphs = F.polymorphs.includes(t) ? F.polymorphs.filter((x) => x !== t) : [...F.polymorphs, t];
    if (!F.polymorphs.length) F.polymorphs = ["Pnma"];
    renderStatic(); updateSummary();
  }));
  renderApps(); renderTiers(); renderGlobal(); renderGenSites();
  $("#gen-groups").innerHTML = Object.keys(ELEMENT_GROUPS).map((g) => `<span class="chip add" data-g="${g}">+ ${g}</span>`).join("");
  $$("#gen-groups .chip").forEach((c) => (c.onclick = () => {
    const inp = lastSiteInput || $("#gen-sites input");
    if (!inp) return;
    const cur = inp.value.split(",").map((s) => s.trim()).filter(Boolean);
    ELEMENT_GROUPS[c.dataset.g].split(",").forEach((e) => { if (!cur.includes(e)) cur.push(e); });
    inp.value = cur.join(","); inp.dispatchEvent(new Event("input"));
  }));
  // algorithms
  $("#lab-algs").innerHTML = Object.entries(META.algorithms).map(([k, v]) => `<div class="tile ${k === F.labAlg ? "on" : ""}" data-a="${k}"><b>${esc(v)}</b></div>`).join("");
  $$("#lab-algs .tile").forEach((t) => (t.onclick = () => { F.labAlg = t.dataset.a; $$("#lab-algs .tile").forEach((x) => x.classList.toggle("on", x === t)); }));
  const n = META.system.cpu_count || 4;
  $("#p-thr").max = n; $("#p-thr").value = n; $("#p-thr-v").textContent = n;
}

function renderApps() {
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
    renderApps(); updateSummary();
  }));
  // parameters of the selected applications
  $("#app-params").innerHTML = F.apps.map((k) => {
    const a = META.applications[k]; const ps = Object.entries(a.params || {}); const tps = Object.entries(a.text_params || {});
    if (!ps.length && !tps.length) return "";
    F.appParams[k] ||= {};
    return `<div class="card-2" style="background:var(--card-2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px">
      <h3 style="margin-bottom:8px">${esc(a.icon)} ${esc(a.name)} — parameters</h3><div class="grid3">` +
      ps.map(([pk, p]) => sliderHTML(`ap-${k}-${pk}`, p, F.appParams[k][pk])).join("") +
      tps.map(([pk, lbl]) => `<div class="field"><label>${esc(lbl)}</label><input class="input" data-tp="${k}|${pk}" value="${esc(F.appParams[k][pk] || "")}"></div>`).join("") + "</div></div>";
  }).join("");
  bindSliders("#app-params", (id, v) => { const [, k, pk] = id.split("-"); F.appParams[k][pk] = v; });
  $$("#app-params [data-tp]").forEach((i) => (i.oninput = () => { const [k, pk] = i.dataset.tp.split("|"); F.appParams[k][pk] = i.value; }));
}

function sliderHTML(id, p, val) {
  const v = val ?? p.default;
  if (p.min === 0 && p.max === 1 && p.step === 1)
    return `<label class="switch" style="align-self:end"><input type="checkbox" id="${id}" data-sl ${v ? "checked" : ""}><i></i>${esc(p.label)}</label>`;
  return `<div class="field"><label>${esc(p.label)} ${p.unit ? `<span class="faint">(${esc(p.unit)})</span>` : ""}</label>
    <div class="slider"><input type="range" id="${id}" data-sl min="${p.min}" max="${p.max}" step="${p.step}" value="${v}"><input class="input" data-num="${id}" value="${v}"></div></div>`;
}
function bindSliders(root, cb) {
  $$(`${root} [data-sl]`).forEach((s) => {
    const num = $(`${root} [data-num="${s.id}"]`);
    if (s.type === "checkbox") { s.onchange = () => cb(s.id, s.checked ? 1 : 0); return; }
    s.oninput = () => { num.value = s.value; cb(s.id, +s.value); };
    if (num) num.onchange = () => { s.value = num.value; cb(s.id, +num.value); };
  });
}
function renderGlobal() {
  $("#global-params").innerHTML = Object.entries(META.global_params).map(([k, p]) => sliderHTML(`gp-${k}`, p, F.global[k])).join("");
  bindSliders("#global-params", (id, v) => { F.global[id.slice(3)] = v; });
}

function renderTiers() {
  const order = Object.keys(META.tiers);
  $("#tiers").innerHTML = order.map((k, i) => {
    const t = META.tiers[k];
    return `<div class="tile ${k === F.tier ? "on" : ""}" data-tier="${k}"><b>${esc(t.label)}</b>
      <div class="hint" style="margin-top:2px">${esc(t.badge)}</div><p>${esc(t.desc)}</p>
      <div class="tier-gauge">${order.map((_, j) => `<span class="${j <= i ? "f" : ""}"></span>`).join("")}</div></div>`;
  }).join("");
  $$("#tiers .tile").forEach((t) => (t.onclick = () => { F.tier = t.dataset.tier; F.models = null; renderTiers(); applyTierDefaults(); updateSummary(); }));
  const mods = F.models || META.tiers[F.tier].models;
  $("#model-chips").innerHTML = Object.entries(META.models).map(([k, m]) =>
    `<span class="chip ${mods.includes(k) ? "on" : ""}" data-m="${k}" title="${esc(m.trained_on)}">${esc(m.label)}${m.download ? " ⤓" : ""}</span>`).join("") +
    `<span class="hint">${mods.length ? "" : "none: composition model only"}</span>`;
  $$("#model-chips .chip").forEach((c) => (c.onclick = () => {
    const cur = [...(F.models || META.tiers[F.tier].models)]; const k = c.dataset.m;
    F.models = cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k];
    renderTiers(); updateSummary();
  }));
}
function applyTierDefaults() {
  const t = META.tiers[F.tier];
  $("#p-fmax").value = t.fmax; $("#p-steps").value = t.steps || 300;
  $("#p-eos").checked = t.eos; $("#p-rattle").checked = t.rattle; $("#p-md").checked = t.md;
  $("#p-eosr").checked = F.tier === "heavy" || F.tier === "ensemble";
  $("#adv-calc").style.opacity = F.tier === "lite" && !(F.models && F.models.length) ? 0.55 : 1;
}

function siteKeys() { return [...new Set(($("#gen-template").value.match(/\{(\w+)\}/g) || []).map((s) => s.slice(1, -1)))]; }
function renderGenSites() {
  const keys = siteKeys();
  const defaults = { A: "La,Pr,Nd,Sm,Gd", B: "Ni,Cu,Co", C: "Fe,Mo,W", X: "Cl,Br,I", M: "Mo,W,Nb,Ta" };
  $("#gen-sites").innerHTML = keys.map((k) => `<div class="field"><label>Site <code>{${k}}</code> elements</label>
    <input class="input mono" data-site="${k}" value="${esc(F.sites[k] ?? defaults[k] ?? "")}"></div>`).join("") || '<span class="hint">no {sites} in template</span>';
  $$("#gen-sites input").forEach((i) => {
    F.sites[i.dataset.site] = i.value;
    i.onfocus = () => (lastSiteInput = i);
    i.oninput = () => { F.sites[i.dataset.site] = i.value; F.scan = null; updateSummary(); };
  });
}
$("#gen-preset").onchange = () => { const v = $("#gen-preset").value; if (v !== "custom") $("#gen-template").value = v; renderGenSites(); F.scan = null; updateSummary(); };
$("#gen-template").oninput = () => { $("#gen-preset").value = "custom"; renderGenSites(); F.scan = null; updateSummary(); };

$$("#src-seg button").forEach((b) => (b.onclick = () => {
  F.source = b.dataset.v; F.scan = null;
  $$("#src-seg button").forEach((x) => x.classList.toggle("on", x === b));
  ["structures", "formulas", "generator"].forEach((s) => $("#src-" + s).classList.toggle("hidden", s !== F.source));
  $("#scan-out").classList.add("hidden"); $("#scan-info").textContent = "";
  updateSummary();
}));
["in-path", "in-pattern", "in-ffile", "in-ftext", "out-dir", "run-name", "family"].forEach((id) => $("#" + id).addEventListener("input", () => { if (id.startsWith("in-")) F.scan = null; updateSummary(); }));
$("#family").addEventListener("change", updateSummary);
$("#p-thr").oninput = () => ($("#p-thr-v").textContent = $("#p-thr").value);
["p-eos", "p-rattle", "p-md", "p-fmax", "p-steps"].forEach((id) => $("#" + id).addEventListener("change", updateSummary));

// ------------------------------------------------------------------ config + summary
function collectConfig() {
  const models = F.models || META.tiers[F.tier].models;
  const cfg = {
    run_name: $("#run-name").value || "screening", output_dir: $("#out-dir").value, source: F.source,
    tier: F.tier, models, applications: F.apps, app_params: F.appParams, global_params: F.global,
    family: $("#family").value, auto_2d: $("#auto2d").checked, build_perovskites: $("#build-pv").checked,
    polymorphs: F.polymorphs, fmax: +$("#p-fmax").value, steps: +$("#p-steps").value, optimizer: $("#p-opt").value,
    keep_symmetry: $("#p-sym").checked, relax_cell: $("#p-cell").checked, rattle: $("#p-rattle").checked,
    eos: $("#p-eos").checked, eos_points: +$("#p-eosn").value, eos_strain: +$("#p-eoss").value, eos_relax: $("#p-eosr").checked,
    md: $("#p-md").checked, md_T: +$("#p-mdT").value, md_steps: +$("#p-mdn").value,
    device: $("#p-dev").value, dtype: $("#p-dtype").value, threads: +$("#p-thr").value,
    export_top: +$("#export-top").value, max_items: +$("#max-items").value,
    custom_models: F.custom,
  };
  if (F.source === "structures") Object.assign(cfg, { input_path: $("#in-path").value.trim(), recursive: $("#in-recursive").checked, pattern: $("#in-pattern").value });
  if (F.source === "formulas") Object.assign(cfg, { input_path: $("#in-ffile").value.trim(), formula_column: $("#in-fcol").value.trim(), formula_text: $("#in-ftext").value });
  if (F.source === "generator") Object.assign(cfg, { template: $("#gen-template").value, sites: F.sites, charge_balanced_only: $("#gen-cb").checked });
  return cfg;
}
const SPEED = { "mace-mp-0-small": 0.0075, "mace-mp-0-medium": 0.016, "mace-mpa-0-medium": 0.03, "mace-omat-0-medium": 0.03, "mace-mp-0-large": 0.05 };
function estimate(cfg) {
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
  const get = ["Metal / semiconductor / insulator call + band gap (±uncertainty) for every material",
    "Structure-family detection, tolerance factors (perovskites), band-edge positions, SQ limit",
    c.applications[0] !== "classify" ? `A 0–100 score for “${apps[0]}” with the reasons behind it` : "",
    c.models.length ? "ML-relaxed structures (CIF) with lattice, density, space group, energy" : "",
    c.models.length && c.eos ? "Bulk modulus from an energy–volume curve" : "",
    c.models.length && c.rattle ? "Symmetry-breaking stability check" : "",
    c.models.length > 1 ? "Model-to-model uncertainty (volume / B spread)" : "",
    "results.csv + HTML report + VASP POSCARs of the best candidates"].filter(Boolean);
  $("#you-get").innerHTML = get.map((g) => `<li>${esc(g)}</li>`).join("");
}

// ------------------------------------------------------------------ scan + run
$("#scan-btn").onclick = scan;
async function scan() {
  const c = collectConfig();
  if (c.source === "structures" && !c.input_path) return toast("Choose an input folder first", "", "warn");
  $("#scan-info").textContent = "reading inputs…"; $("#scan-btn").disabled = true;
  try {
    const r = await api("/api/scan", c);
    if (!r.ok) throw new Error(r.error);
    F.scan = r;
    const bad = r.items.filter((i) => i.error).length;
    $("#scan-info").innerHTML = `<b>${r.n}</b> items found${bad ? ` · <span class="bad">${bad} unreadable</span>` : ""}${r.n > r.items.length ? ` · showing first ${r.items.length}` : ""}`;
    $("#scan-out").classList.remove("hidden");
    $("#scan-out").innerHTML = `<div class="tbl-wrap" style="max-height:260px;min-height:0"><table class="tbl"><thead><tr><th>#</th><th>Name</th><th>Formula</th><th class="num">Atoms</th><th>Detected family</th><th></th></tr></thead><tbody>` +
      r.items.map((i, k) => `<tr><td class="faint">${k + 1}</td><td class="nm">${esc(i.name)}</td><td class="mono">${esc(i.formula || "")}</td><td class="num">${i.natoms ?? "–"}</td><td>${esc(i.family || "")}</td><td>${i.error ? `<span class="pill error" title="${esc(i.error)}">unreadable</span>` : ""}</td></tr>`).join("") + "</tbody></table></div>";
  } catch (e) {
    $("#scan-info").innerHTML = `<span class="bad">${esc(e.message)}</span>`; F.scan = null;
  } finally { $("#scan-btn").disabled = false; updateSummary(); }
}
$("#run-btn").onclick = startRun;
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key === "Enter" && $("#v-new").classList.contains("active")) startRun();
  if (e.key === "Escape") closeDrawer();
});
async function startRun() {
  const c = collectConfig();
  if (c.source === "structures" && !c.input_path) return toast("No input", "Choose a folder or file with structures (step 1).", "warn");
  if (c.source === "formulas" && !c.input_path && !c.formula_text.trim()) return toast("No input", "Choose a file or paste formulas (step 1).", "warn");
  try {
    localStorage.setItem("lastcfg", JSON.stringify({ c, F: { ...F, scan: null } }));
  } catch (e) { }
  try {
    const r = await api("/api/run", { kind: "screen", ...c });
    toast("Screening started", r.run_dir, "info");
    RES = { rows: [], cfg: c, runDir: r.run_dir, status: "running", live: true };
    renderResults();
    go("monitor");
  } catch (e) { toast("Could not start", e.message, "error", 8000); }
}
$("#try-examples").onclick = (e) => {
  e.preventDefault();
  const ex = (META.settings.app_root || "") + "\\examples\\structures";
  $$("#src-seg button")[0].click();
  $("#in-path").value = META.examples || ex; updateSummary(); scan();
};
$("#ex-formulas").onclick = (e) => { e.preventDefault(); $("#in-ffile").value = (META.examples || "").replace(/structures$/, "formulas.csv"); F.scan = null; updateSummary(); };
$("#load-preset").onclick = () => {
  try {
    const s = JSON.parse(localStorage.getItem("lastcfg"));
    if (!s) return toast("No previous settings stored yet", "", "warn");
    restoreConfig(s); toast("Settings of the last run restored", "", "ok");
  } catch (e) { toast("Could not restore", e.message, "error"); }
};
$("#save-preset").onclick = () => {
  try { localStorage.setItem("lastcfg", JSON.stringify({ c: collectConfig(), F: { ...F, scan: null } })); toast("Settings saved", "Restore them later with “Load settings…”", "ok"); } catch (e) { }
};
function restoreConfig(s) {
  const c = s.c; Object.assign(F, s.F || {}); F.scan = null;
  $$("#src-seg button").find((b) => b.dataset.v === c.source)?.click();
  const set = (id, v) => { if (v !== undefined && $("#" + id)) $("#" + id).value = v; };
  const chk = (id, v) => { if (v !== undefined && $("#" + id)) $("#" + id).checked = !!v; };
  set("in-path", c.source === "structures" ? c.input_path : ""); chk("in-recursive", c.recursive); set("in-pattern", c.pattern);
  set("in-ffile", c.source === "formulas" ? c.input_path : ""); set("in-fcol", c.formula_column); set("in-ftext", c.formula_text);
  if (c.template) { set("gen-template", c.template); $("#gen-preset").value = [...$("#gen-preset").options].some((o) => o.value === c.template) ? c.template : "custom"; }
  set("family", c.family); chk("auto2d", c.auto_2d); chk("build-pv", c.build_perovskites);
  set("p-fmax", c.fmax); set("p-steps", c.steps); set("p-opt", c.optimizer); chk("p-sym", c.keep_symmetry); chk("p-cell", c.relax_cell);
  chk("p-rattle", c.rattle); chk("p-eos", c.eos); set("p-eosn", c.eos_points); set("p-eoss", c.eos_strain); chk("p-eosr", c.eos_relax);
  chk("p-md", c.md); set("p-mdT", c.md_T); set("p-mdn", c.md_steps); set("p-dev", c.device); set("p-dtype", c.dtype); set("p-thr", c.threads);
  set("out-dir", c.output_dir); set("run-name", c.run_name); set("export-top", c.export_top); set("max-items", c.max_items);
  $("#p-thr-v").textContent = $("#p-thr").value;
  renderStatic(); updateSummary();
}

// ------------------------------------------------------------------ polling
async function poll() {
  if (P.busy) return; P.busy = true;
  try {
    const s = await api(`/api/status?log=${P.log}&res=${P.res}&err=${P.err}&hist=150`);
    updateSys(s.sys || {}, s.hist || []);
    if (s.job) handleJob(s.job);
  } catch (e) { /* server restarting */ }
  P.busy = false;
}
function handleJob(j) {
  if (j.run_dir !== P.runDir) {
    Object.assign(P, { runDir: j.run_dir, kind: j.kind, log: 0, res: 0, err: 0, logs: [], errors: [], lastState: null });
    $("#log").innerHTML = ""; renderErrors();
    if (j.kind === "screen" && (!RES.runDir || RES.runDir !== j.run_dir)) { RES = { rows: [], cfg: j.cfg, runDir: j.run_dir, status: j.state, live: true }; }
    return; // next poll fetches from zero
  }
  if (j.logs.length) { P.log = j.logs[j.logs.length - 1].i; appendLogs(j.logs); }
  if (j.errors.length) { P.err += j.errors.length; P.errors.push(...j.errors); renderErrors(); toast("Problem with " + (j.errors[j.errors.length - 1].item || "a material"), j.errors[j.errors.length - 1].msg, "error", 7000); }
  if (j.results.length) {
    P.res += j.results.length;
    if (j.kind === "screen" && RES.runDir === j.run_dir) { RES.rows.push(...j.results); RES.live = true; renderResults(); }
  }
  P.opt = j.opt || [];
  updateMonitor(j);
  if (j.kind === "train") updateLab(j);
  const finished = ["completed", "cancelled", "failed"].includes(j.state);
  if (finished && P.lastState && !["completed", "cancelled", "failed"].includes(P.lastState)) onFinished(j);
  P.lastState = j.state;
}
async function onFinished(j) {
  const kind = j.state === "completed" ? "ok" : j.state === "failed" ? "error" : "warn";
  const d = j.done || {};
  toast(`${j.kind === "train" ? "Training" : "Screening"} ${j.state}`, j.kind === "train" ? "" : `${d.n_ok ?? 0} ok · ${d.n_err ?? 0} errors`, kind, 9000);
  if (j.kind === "screen" && j.state !== "failed") {
    try { await loadRun(j.run_dir, false); } catch (e) { }
  }
  loadHistory();
}

// ------------------------------------------------------------------ monitor
function setState(state) {
  const el = $("#tb-state");
  el.className = "pill " + state;
  el.innerHTML = `<span class="dot"></span><span>${esc(state[0].toUpperCase() + state.slice(1))}</span>`;
}
function updateMonitor(j) {
  const p = j.progress || {};
  const running = ["starting", "running", "paused", "cancelling"].includes(j.state);
  setState(j.state);
  const pct = Math.min(100, p.pct || (j.state === "completed" ? 100 : 0));
  const shown = j.state === "completed" ? 100 : pct;
  $("#m-pct").textContent = Math.floor(shown) + "%";
  $("#ring-fg").style.strokeDashoffset = 314.16 * (1 - shown / 100);
  $("#nb-pct").classList.toggle("hidden", !running); $("#nb-pct").textContent = Math.floor(pct) + "%";
  $("#m-item").textContent = j.current_item || (j.state === "completed" ? "All done" : "–");
  $("#m-stage").textContent = j.state === "paused" ? "paused" : (p.stage || "–") + (p.step ? ` · step ${p.step}` : "") + (p.fmax ? ` · fmax ${(+p.fmax).toFixed(4)} eV/Å` : "");
  $("#m-itembar").style.width = (running ? p.item_pct || 0 : 100) + "%";
  const n = (j.plan && j.plan.n_items) || p.n_items || 0;
  $("#m-items").textContent = `${j.n_results} / ${n} ${j.kind === "train" ? "steps" : "materials"} finished`;
  $("#m-eta").innerHTML = running ? (j.state === "paused" ? "paused" : fmtTime(p.eta_s)) : (j.state === "completed" ? "done" : "–");
  $("#m-eta-s").textContent = running && p.eta_s ? "finishes ≈ " + new Date(Date.now() + p.eta_s * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : (j.plan && j.plan.est_total_s ? "first estimate " + fmtTime(j.plan.est_total_s) : "");
  $("#m-el").textContent = fmtTime(p.elapsed_s);
  $("#m-rate").textContent = j.n_results && p.elapsed_s ? `${(p.elapsed_s / j.n_results).toFixed(1)} s per material` : "–";
  if (j.kind === "screen") {
    const rows = RES.runDir === j.run_dir ? RES.rows : [];
    const c = (k) => rows.filter((r) => r.e_class === k).length;
    $("#m-found").innerHTML = `${c("Metal")}<small>M</small> ${c("Semiconductor")}<small>S</small> ${c("Insulator")}<small>I</small>`;
  }
  const cfg = j.cfg || {};
  $("#mon-title").textContent = (j.kind === "train" ? "Training: " : "") + (cfg.run_name || cfg.model_name || "Live monitor");
  $("#mon-sub").innerHTML = `<span class="mono" style="font-size:11.5px">${esc(j.run_dir)}</span>`;
  $("#btn-pause").disabled = !running || j.state === "cancelling";
  $("#btn-pause").innerHTML = j.state === "paused" ? '<svg data-i="play"></svg>Resume' : '<svg data-i="pause"></svg>Pause';
  paintIcons($("#btn-pause"));
  $("#btn-cancel").disabled = !running || j.state === "cancelling";
  $("#btn-folder").disabled = false; $("#btn-view-res").disabled = j.kind !== "screen";
  $("#ts-text").textContent = running ? `${j.state === "paused" ? "Paused" : "Screening"}… ${j.current_item || ""}` : `${j.state}`;
  $("#ts-k").textContent = running ? `${Math.floor(pct)}% · ${fmtTime(p.eta_s)} left · ${j.n_errors} errors` : `${j.n_results} results · ${j.n_errors} errors`;
  $("#term-status .spin").style.visibility = running && j.state !== "paused" ? "visible" : "hidden";
  $("#conv-label").textContent = j.opt_label ? j.opt_label.replace("|", " · ") : "–";
  P.fmaxTarget = cfg.fmax;
  drawConv();
}
$("#btn-pause").onclick = () => api("/api/control", { action: P.lastState === "paused" ? "resume" : "pause" });
$("#btn-cancel").onclick = () => { if (confirm("Cancel the running calculation? Results finished so far are kept.")) api("/api/control", { action: "cancel" }); };
$("#btn-folder").onclick = () => P.runDir && api("/api/open", { path: P.runDir }).catch((e) => toast("Cannot open", e.message, "error"));
$("#btn-view-res").onclick = () => go("results");

function appendLogs(logs) {
  const box = $("#log"); const filt = $("#log-filter .on").dataset.v;
  const frag = document.createDocumentFragment();
  logs.forEach((l) => {
    P.logs.push(l);
    const d = document.createElement("div");
    const sub = l.level === "info" && /^\s{2}/.test(l.msg);
    d.className = "tl " + l.level + (sub ? " sub" : ""); d.dataset.lv = l.level;
    d.innerHTML = `<span class="ts">${new Date(l.t * 1000).toLocaleTimeString([], { hour12: false })}</span><span class="m">${esc(l.msg.trim())}</span>`;
    if (!logMatch(l.level, filt)) d.style.display = "none";
    frag.appendChild(d);
  });
  box.appendChild(frag);
  while (box.childElementCount > 4000) box.firstChild.remove();
  if ($("#log-follow").checked) box.scrollTop = box.scrollHeight;
}
function logMatch(lv, f) { return f === "all" || lv === f || (f === "engine" && (lv === "engine" || lv === "stderr" || lv === "debug")) || (f === "warn" && lv === "warn"); }
$$("#log-filter button").forEach((b) => (b.onclick = () => {
  $$("#log-filter button").forEach((x) => x.classList.toggle("on", x === b));
  $$("#log .tl").forEach((d) => (d.style.display = logMatch(d.dataset.lv, b.dataset.v) ? "" : "none"));
}));
$("#log-copy").onclick = () => { navigator.clipboard.writeText(P.logs.map((l) => `[${new Date(l.t * 1000).toLocaleTimeString()}] ${l.level} ${l.msg}`).join("\n")); toast("Log copied", "", "ok"); };

// system meters
function updateSys(s, hist) {
  P.hist = hist;
  if (s.cpu !== undefined) {
    $("#mm-cpu").style.width = s.cpu + "%"; $("#mm-cpu-v").textContent = Math.round(s.cpu) + "%";
    $("#mm-ram").style.width = s.ram_pct + "%"; $("#mm-ram-v").textContent = Math.round(s.ram_pct) + "%";
    $("#c-cpu").innerHTML = Math.round(s.cpu) + "<small>%</small>";
    $("#c-proc").innerHTML = s.proc_cpu !== undefined ? Math.round(s.proc_cpu) + "<small>%</small>" : "–";
    $("#c-ram").innerHTML = `${s.ram_used_gb}<small>/ ${s.ram_total_gb} GB</small>`;
    $("#c-thr").textContent = s.proc_threads ?? "–";
    const cores = $("#cores");
    if (cores.childElementCount !== (s.per_core || []).length) cores.innerHTML = (s.per_core || []).map(() => "<div><i></i></div>").join("");
    (s.per_core || []).forEach((v, i) => (cores.children[i].firstChild.style.height = v + "%"));
  }
  if ($("#v-monitor").classList.contains("active")) drawCPU();
}

// ------------------------------------------------------------------ canvas charts
function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
function prepCanvas(cv) {
  const r = window.devicePixelRatio || 1; const w = cv.clientWidth; const h = +cv.getAttribute("height");
  if (cv.width !== w * r) { cv.width = w * r; cv.height = h * r; cv.style.height = h + "px"; }
  const g = cv.getContext("2d"); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h);
  return [g, w, h];
}
function drawCharts() { drawCPU(); drawConv(); }
function drawCPU() {
  const cv = $("#cpu-chart"); if (!cv.clientWidth) return;
  const [g, w, h] = prepCanvas(cv);
  const H = P.hist; const n = 150;
  g.strokeStyle = css("--line"); g.lineWidth = 1;
  [0, 50, 100].forEach((y) => { const yy = 6 + (h - 12) * (1 - y / 100); g.beginPath(); g.moveTo(0, yy); g.lineTo(w, yy); g.stroke(); });
  const line = (key, col, fill) => {
    if (H.length < 2) return;
    g.beginPath();
    H.forEach((p, i) => { const x = w - (H.length - 1 - i) * (w / (n - 1)); const y = 6 + (h - 12) * (1 - (p[key] || 0) / 100); i ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.strokeStyle = col; g.lineWidth = 1.8; g.stroke();
    if (fill) { g.lineTo(w, h); g.lineTo(w - (H.length - 1) * (w / (n - 1)), h); g.closePath(); g.fillStyle = fill; g.fill(); }
  };
  line("ram", css("--green")); line("cpu", css("--accent"), css("--accent-soft")); line("proc_cpu", css("--blue"));
}
function drawConv() {
  const cv = $("#conv-chart"); if (!cv.clientWidth) return;
  const [g, w, h] = prepCanvas(cv);
  const pts = P.opt.filter((p) => p[1] > 0);
  const L = 40, B = 22, T = 8;
  g.font = "11px " + css("--mono"); g.fillStyle = css("--muted"); g.strokeStyle = css("--line"); g.lineWidth = 1;
  const lo = -3, hi = 2; // log10 fmax range 1e-3 .. 1e2
  for (let e = lo; e <= hi; e++) { const y = T + (h - T - B) * (1 - (e - lo) / (hi - lo)); g.beginPath(); g.moveTo(L, y); g.lineTo(w, y); g.stroke(); g.fillText(`1e${e}`, 4, y + 4); }
  if (!pts.length) { g.fillStyle = css("--faint"); g.fillText("waiting for a structure relaxation…", L + 14, h / 2); return; }
  const maxS = Math.max(20, pts[pts.length - 1][0]);
  const X = (s) => L + (w - L - 8) * (s / maxS);
  const Y = (f) => T + (h - T - B) * (1 - (Math.log10(Math.max(f, 1e-3)) - lo) / (hi - lo));
  if (P.fmaxTarget) { g.setLineDash([5, 4]); g.strokeStyle = css("--green"); g.beginPath(); g.moveTo(L, Y(P.fmaxTarget)); g.lineTo(w, Y(P.fmaxTarget)); g.stroke(); g.setLineDash([]); }
  g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1]))));
  g.strokeStyle = css("--accent"); g.lineWidth = 2; g.stroke();
  const last = pts[pts.length - 1];
  g.fillStyle = css("--accent"); g.beginPath(); g.arc(X(last[0]), Y(last[1]), 3.5, 0, 7); g.fill();
  g.fillStyle = css("--muted"); g.fillText(`step ${last[0]}  ·  fmax ${last[1].toExponential(2)} eV/Å  ·  E ${last[2].toFixed(3)} eV`, L + 6, h - 6);
}
window.addEventListener("resize", () => setTimeout(drawCharts, 50));

// ------------------------------------------------------------------ results
const COLS = [
  ["rank", "#", 1], ["name", "Material"], ["formula", "Formula"], ["score", "Score"], ["e_class", "Class"], ["gap_eV", "Gap (eV)", 1],
  ["p_metal", "P(metal)", 1], ["family_label", "Family"], ["spacegroup", "Space group"], ["a", "a (Å)", 1], ["b", "b (Å)", 1], ["c", "c (Å)", 1],
  ["density", "ρ (g/cm³)", 1], ["B_GPa", "B (GPa)", 1], ["stability_score", "Stability", 1], ["SQ_efficiency_pct", "SQ limit %", 1],
  ["tolerance_t", "t", 1], ["CBM_vac_eV", "CBM (eV)", 1], ["VBM_vac_eV", "VBM (eV)", 1], ["time_s", "Time (s)", 1], ["warnings", "⚠"],
];
let SORT = { k: "score", dir: -1 }; let FILTER = "all"; let SEL = null;
function scoreOf(r) { const a = $("#res-app").value || (RES.cfg?.applications || [])[0]; return r.scores?.[a]?.score ?? null; }
function renderResults() {
  const rows = RES.rows || [];
  $("#nb-res").classList.toggle("hidden", !rows.length); $("#nb-res").textContent = rows.length;
  ["#res-csv", "#res-report", "#res-dir"].forEach((b) => ($(b).disabled = !RES.runDir || RES.live));
  $("#res-dir").disabled = !RES.runDir;
  const apps = RES.cfg?.applications || [];
  const sel = $("#res-app").value;
  $("#res-app").innerHTML = apps.map((a) => `<option value="${a}">${esc(META.applications[a]?.name || a)}</option>`).join("");
  if (apps.includes(sel)) $("#res-app").value = sel;
  $("#res-sub").innerHTML = RES.runDir ? `${RES.live ? '<span class="pill running"><span class="dot"></span>live</span> ' : ""}<span class="mono" style="font-size:11.5px">${esc(RES.runDir)}</span>` : "Nothing loaded yet.";
  const ok = rows.filter((r) => r.status === "ok");
  const cnt = (k) => ok.filter((r) => r.e_class === k).length;
  const best = [...ok].sort((a, b) => (scoreOf(b) ?? -1) - (scoreOf(a) ?? -1))[0];
  $("#res-cards").innerHTML = rows.length ? [
    ["Materials", rows.length, `${rows.length - ok.length} errors`],
    ["Metals / conductors", cnt("Metal"), "gap ≈ 0"],
    ["Semiconductors", cnt("Semiconductor"), `gap ${META.global_params.metal_cut.default}–${(RES.cfg?.global_params?.semi_max ?? 4)} eV`],
    ["Insulators", cnt("Insulator"), best && scoreOf(best) !== null ? `best: ${best.name} (${scoreOf(best)})` : "wide gap"],
  ].map(([k, v, s]) => `<div class="card stat"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${esc(s)}</div></div>`).join("") : "";
  $("#res-filter").innerHTML = ["all", "Metal", "Semiconductor", "Insulator", "error"].map((f) => `<span class="chip ${FILTER === f ? "on" : ""}" data-f="${f}">${f === "all" ? "All" : f === "error" ? "Errors" : f + "s"}</span>`).join("");
  $$("#res-filter .chip").forEach((c) => (c.onclick = () => { FILTER = c.dataset.f; renderResults(); }));
  const q = $("#res-q").value.toLowerCase();
  let view = rows.filter((r) => (FILTER === "all" || (FILTER === "error" ? r.status === "error" : r.e_class === FILTER)) &&
    (!q || [r.name, r.formula, r.reduced_formula, r.family_label, r.spacegroup, r.e_class].join(" ").toLowerCase().includes(q)));
  const key = (r) => SORT.k === "score" ? scoreOf(r) : SORT.k === "warnings" ? (r.warnings || []).length : r[SORT.k];
  view.sort((a, b) => { const x = key(a), y = key(b); if (x === y) return 0; if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1; return (x > y ? 1 : -1) * SORT.dir; });
  $("#res-empty").classList.toggle("hidden", rows.length > 0);
  $("#res-table thead").innerHTML = rows.length ? "<tr>" + COLS.map(([k, l, n]) => `<th data-k="${k}" class="${n ? "num" : ""} ${SORT.k === k ? "sorted" : ""}">${l}${SORT.k === k ? (SORT.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>" : "";
  $$("#res-table th").forEach((th) => (th.onclick = () => { SORT = { k: th.dataset.k, dir: SORT.k === th.dataset.k ? -SORT.dir : (["name", "formula", "rank"].includes(th.dataset.k) ? 1 : -1) }; renderResults(); }));
  $("#res-table tbody").innerHTML = view.map((r) => {
    const s = scoreOf(r);
    const cells = COLS.map(([k, , n]) => {
      if (k === "score") return `<td>${s === null ? '<span class="faint">–</span>' : `<div class="scorebar"><div class="bar ${s > 66 ? "green" : ""}"><i style="width:${s}%"></i></div><b>${s}</b></div>`}</td>`;
      if (k === "e_class") return `<td>${r.status === "error" ? '<span class="pill error">error</span>' : `<span class="pill ${(r.e_class || "").toLowerCase()}">${esc(r.e_class)}</span>${r.e_class_note ? ' <span class="faint" title="uncertain">?</span>' : ""}`}</td>`;
      if (k === "name") return `<td class="nm" title="${esc(r.name)}">${esc(r.name)}</td>`;
      if (k === "formula") return `<td class="mono">${esc(r.reduced_formula || r.formula || "")}</td>`;
      if (k === "warnings") { const w = (r.warnings || []).length + (r.status === "error" ? 1 : 0); return `<td title="${esc((r.warnings || []).join("\n") || r.error || "")}">${w ? `<span class="warn-ic">⚠ ${w}</span>` : ""}</td>`; }
      if (k === "gap_eV" && r.gap_eV !== undefined) return `<td class="num">${fmtNum(r.gap_eV, 2)}<span class="faint"> ±${fmtNum(r.gap_std_eV, 1)}</span></td>`;
      return `<td class="${n ? "num" : ""}">${esc(fmtNum(r[k], k === "p_metal" ? 2 : 3))}</td>`;
    }).join("");
    return `<tr data-i="${rows.indexOf(r)}" class="${SEL === r ? "sel" : ""}">${cells}</tr>`;
  }).join("");
  $$("#res-table tbody tr").forEach((tr) => (tr.onclick = () => openDrawer(rows[+tr.dataset.i])));
}
$("#res-q").oninput = renderResults; $("#res-app").onchange = renderResults;
$("#res-csv").onclick = () => api("/api/open", { path: RES.runDir + "\\results.csv" }).catch((e) => toast("Cannot open", e.message, "error"));
$("#res-report").onclick = () => api("/api/open", { path: RES.runDir + "\\report.html" }).catch((e) => toast("Cannot open", e.message, "error"));
$("#res-dir").onclick = () => api("/api/open", { path: RES.runDir }).catch((e) => toast("Cannot open", e.message, "error"));
$("#res-load").onclick = async () => { const r = await api("/api/pick", { kind: "folder", start: META.settings.output_dir }); if (r.path) loadRun(r.path, true); };
async function loadRun(dir, jump) {
  try {
    const j = await api("/api/load_run", { path: dir });
    RES = { rows: j.results || [], cfg: j.config, runDir: dir, status: j.status, live: false };
    SORT = { k: "score", dir: -1 }; renderResults(); if (jump) go("results");
  } catch (e) { toast("Could not open run", e.message + " (is results.json there?)", "error", 8000); }
}

// drawer
function closeDrawer() { $("#drawer").classList.remove("open"); SEL = null; $$("#res-table tr.sel").forEach((t) => t.classList.remove("sel")); }
$("#dr-close").onclick = closeDrawer;
function kv(pairs) { return `<dl class="kv">${pairs.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>`; }
function bandSVG(r) {
  if (r.CBM_vac_eV === undefined) return "";
  const lo = -8.5, hi = -2.5, H = 170, W = 300;
  const y = (e) => 10 + (H - 20) * (hi - e) / (hi - lo);
  const lv = [[-4.44, "H⁺/H₂"], [-5.67, "O₂/H₂O"], [-3.91, "CO₂/CO"]];
  const metal = r.e_class === "Metal";
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:340px;background:var(--card-2);border-radius:10px">
    ${[-8, -7, -6, -5, -4, -3].map((e) => `<text x="6" y="${y(e) + 4}" font-size="10" fill="var(--faint)">${e}</text><line x1="26" x2="${W}" y1="${y(e)}" y2="${y(e)}" stroke="var(--line)"/>`).join("")}
    ${metal ? `<line x1="90" x2="170" y1="${y(r.CBM_vac_eV)}" y2="${y(r.CBM_vac_eV)}" stroke="var(--amber)" stroke-width="3"/><text x="96" y="${y(r.CBM_vac_eV) - 6}" font-size="10.5" fill="var(--muted)">E_F ≈ ${(+r.CBM_vac_eV).toFixed(2)}</text>`
      : `<rect x="90" y="${y(r.CBM_vac_eV) - 18}" width="80" height="18" rx="3" fill="var(--blue-soft)" stroke="var(--blue)"/><text x="96" y="${y(r.CBM_vac_eV) - 5}" font-size="10.5" fill="var(--ink-2)">CB ${(+r.CBM_vac_eV).toFixed(2)}</text>
    <rect x="90" y="${y(r.VBM_vac_eV)}" width="80" height="18" rx="3" fill="var(--accent-soft)" stroke="var(--accent)"/><text x="96" y="${y(r.VBM_vac_eV) + 13}" font-size="10.5" fill="var(--ink-2)">VB ${(+r.VBM_vac_eV).toFixed(2)}</text>
    <text x="96" y="${(y(r.CBM_vac_eV) + y(r.VBM_vac_eV)) / 2 + 4}" font-size="10.5" fill="var(--muted)">Eg ${(+r.gap_eV).toFixed(2)} eV</text>`}
    ${lv.map(([e, l]) => `<line x1="180" x2="${W - 6}" y1="${y(e)}" y2="${y(e)}" stroke="var(--green)" stroke-dasharray="4 3"/><text x="${W - 8}" y="${y(e) - 3}" font-size="10" text-anchor="end" fill="var(--green)">${l}</text>`).join("")}
    <text x="30" y="${H - 2}" font-size="9.5" fill="var(--faint)">eV vs vacuum (Mulliken / Butler–Ginley estimate)</text></svg>`;
}
function openDrawer(r) {
  SEL = r; renderResults();
  const apps = RES.cfg?.applications || [];
  $("#dr-head").innerHTML = `<div class="row" style="gap:8px"><h2 style="font-size:18px">${esc(r.name)}</h2>${r.status === "error" ? '<span class="pill error">error</span>' : `<span class="pill ${(r.e_class || "").toLowerCase()}">${esc(r.e_class)}</span>`}</div>
    <div class="mono muted" style="margin-top:3px">${esc(r.reduced_formula || r.formula || "")}${r.rank ? ` · rank #${r.rank}` : ""}</div>`;
  let h = "";
  if (r.status === "error") h += `<div class="err-item"><b>${esc(r.error)}</b><div class="hint">Full trace in the Error Log.</div></div>`;
  if ((r.warnings || []).length) h += `<div class="sec-t">Warnings</div><ul class="warnbox">${r.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`;
  if (r.scores && apps.length) {
    h += `<div class="sec-t">Application scores</div>`;
    h += apps.map((a) => { const s = r.scores[a]; if (!s || s.score === null) return ""; return `<div style="margin-bottom:10px"><div class="row"><b>${esc(META.applications[a].name)}</b><span class="grow"></span><b>${s.score}</b>/100</div>
      <div class="bar ${s.score > 66 ? "green" : ""}" style="height:6px;margin:5px 0"><i style="width:${s.score}%"></i></div><ul class="why">${s.why.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>`; }).join("");
  }
  if (r.gap_eV !== undefined) {
    h += `<div class="sec-t">Electronic</div>` + kv([
      ["Classification", `${esc(r.e_class)} <span class="faint">(confidence ${(100 * r.class_confidence).toFixed(0)} %)</span>`],
      ["Band gap", `${fmtNum(r.gap_eV, 2)} ± ${fmtNum(r.gap_std_eV, 2)} eV`],
      ["Gap if non-metal", `${fmtNum(r.gap_if_nonmetal_eV, 2)} eV`], ["P(metal)", fmtNum(r.p_metal, 3)],
      ["SQ efficiency limit", r.SQ_efficiency_pct ? r.SQ_efficiency_pct + " %" : "–"], ["Mulliken χ", r.chi_eV + " eV"],
    ]) + `<div style="margin-top:10px">${bandSVG(r)}</div>`;
  }
  h += `<div class="sec-t">Structure</div>` + kv([
    ["Family", esc(r.family_label)], ["Dimensionality", esc(r.dimensionality)], ["Layers", r.layer_formulas ? esc(r.layer_formulas.join(" / ")) : null],
    ["Space group", r.spacegroup ? `${esc(r.input_spacegroup ? r.input_spacegroup + " → " : "")}${esc(r.spacegroup)} (#${r.sg_number})` : null],
    ["Lattice a, b, c", r.a ? `${fmtNum(r.a, 4)}, ${fmtNum(r.b, 4)}, ${fmtNum(r.c, 4)} Å` : null],
    ["Angles α, β, γ", r.alpha ? `${r.alpha}°, ${r.beta}°, ${r.gamma}°` : null], ["Volume / atom", r.V_atom ? r.V_atom + " Å³" : null],
    ["Density", r.density ? r.density + " g/cm³" : null], ["Atoms in cell", r.natoms], ["Energy", r.E_atom ? r.E_atom + " eV/atom" : null],
    ["Residual force / pressure", r.fmax !== undefined ? `${fmtNum(r.fmax, 4)} eV/Å · ${fmtNum(r.pressure_GPa, 3)} GPa` : null],
    ["Structure source", esc(r.structure_source)],
  ]);
  if (r.polymorph_ranking) h += `<div class="sec-t">Polymorph search (meV / formula unit)</div>` + kv(Object.entries(r.polymorph_ranking).sort((a, b) => a[1] - b[1]).map(([p, e]) => [p, e === 0 ? "<b>0 (lowest)</b>" : "+" + e]));
  if (r.tolerance_t !== undefined && r.tolerance_t !== null) h += `<div class="sec-t">Perovskite descriptors</div>` + kv([["Goldschmidt t", r.tolerance_t], ["Octahedral factor μ", r.octahedral_mu], ["Bartel τ (< 4.18 = perovskite)", r.bartel_tau], ["P(perovskite) from τ", r.perovskite_prob_tau], ["A / B site", `${esc(r.A_site)} / ${esc(r.B_site)}`]]);
  h += `<div class="sec-t">Stability &amp; mechanics</div>` + kv([["Stability score", r.stability_score], ["Bulk modulus", r.B_GPa ? fmtNum(r.B_GPa, 1) + " GPa" : null],
    ["Shake test", r.rattle_stable === undefined ? null : r.rattle_stable ? "✓ stays in its minimum" : "✗ finds a lower-symmetry structure"],
    ["MD test", r.md_stable === undefined ? null : r.md_stable ? "✓ stable" : "✗ large displacements"],
    ["Model volume spread", r.V_spread_pct !== undefined ? r.V_spread_pct + " %" : null], ["Model B spread", r.B_spread_GPa !== undefined ? r.B_spread_GPa + " GPa" : null]]);
  if (r.mlip && Object.keys(r.mlip).length) {
    h += `<div class="sec-t">Per model</div><div class="scroll-x"><table class="tbl" style="font-size:12px"><thead><tr><th>Model</th><th class="num">E (eV/at)</th><th class="num">V/at</th><th>SG</th><th class="num">B</th><th class="num">steps</th></tr></thead><tbody>` +
      Object.entries(r.mlip).map(([m, d]) => `<tr><td>${esc(META.models[m]?.label || m)}</td><td class="num">${fmtNum(d.E_atom, 4)}</td><td class="num">${fmtNum(d.V_atom, 3)}</td><td>${esc(d.spacegroup)}</td><td class="num">${fmtNum(d.B_GPa, 1)}</td><td class="num">${d.steps}${d.converged ? "" : "!"}</td></tr>`).join("") + "</tbody></table></div>";
  }
  const fl = r.flags || {};
  h += `<div class="sec-t">Composition</div>` + kv([["Oxidation states", fl.oxidation_states ? Object.entries(fl.oxidation_states).map(([e, q]) => `${e}<sup>${q > 0 ? "+" : ""}${q}</sup>`).join(" ") : "none found"],
    ["Open-shell (magnetic) ions", (fl.magnetic_ions || []).join(", ") || "none"], ["d⁰ cations", (fl.d0_cations || []).join(", ") || "none"],
    ["Toxic", (fl.toxic || []).join(", ") || "none"], ["Rare / precious", (fl.precious || []).join(", ") || "none"], ["Mean atomic mass", fl.mean_atomic_mass]]);
  h += `<div class="sec-t">Files</div><div class="row">` + (r.cif ? `<button class="btn sm" data-open="${esc(RES.runDir + "\\" + r.cif)}">Relaxed CIF</button>` : "") +
    (r.input_file ? `<button class="btn sm" data-open="${esc(r.input_file)}">Input file</button>` : "") + `<button class="btn sm" id="dr-copy">Copy JSON</button></div>`;
  $("#dr-body").innerHTML = h;
  $$("#dr-body [data-open]").forEach((b) => (b.onclick = () => api("/api/open", { path: b.dataset.open }).catch((e) => toast("Cannot open", e.message, "error"))));
  $("#dr-copy").onclick = () => { navigator.clipboard.writeText(JSON.stringify(r, null, 1)); toast("Copied", "", "ok"); };
  $("#drawer").classList.add("open");
}

// ------------------------------------------------------------------ history
async function loadHistory() {
  const runs = await api("/api/runs").catch(() => []);
  $("#hist").innerHTML = runs.length ? runs.map((r) => `<div class="li"><div class="grow"><b>${esc(r.name)}</b>
    <div class="hint">${new Date(r.mtime * 1000).toLocaleString()} · ${esc(r.kind || "screen")} · ${esc(r.tier || "")} · ${esc((r.apps || []).map((a) => META.applications[a]?.name || a).join(", "))}${r.n !== undefined && r.n !== null ? ` · ${r.n} results` : ""}</div>
    <div class="hint mono">${esc(r.path)}</div></div><span class="pill ${esc(r.status)}">${esc(r.status)}</span>
    ${r.kind !== "train" ? `<button class="btn sm" data-load="${esc(r.path)}" ${r.status === "incomplete" ? "disabled" : ""}>Open</button>` : ""}<button class="btn sm" data-open="${esc(r.path)}">Folder</button></div>`).join("")
    : `<div class="empty"><div class="big">◷</div>No runs yet.</div>`;
  $$("#hist [data-load]").forEach((b) => (b.onclick = () => loadRun(b.dataset.load, true)));
  $$("#hist [data-open]").forEach((b) => (b.onclick = () => api("/api/open", { path: b.dataset.open })));
}
$("#hist-refresh").onclick = loadHistory;

// ------------------------------------------------------------------ errors
function renderErrors() {
  const n = P.errors.length;
  $("#nb-err").classList.toggle("hidden", !n); $("#nb-err").textContent = n;
  $("#err-open").disabled = !P.runDir;
  $("#errs").innerHTML = n ? P.errors.slice().reverse().map((e) => `<div class="err-item"><div class="row"><b>${esc(e.item || "")}</b><span class="grow"></span><span class="hint">${new Date(e.t * 1000).toLocaleTimeString()}</span></div>
    <div style="margin-top:4px">${esc(e.msg)}</div>${e.tb ? `<details><summary class="hint" style="cursor:pointer;margin-top:6px">technical details</summary><pre>${esc(e.tb)}</pre></details>` : ""}</div>`).join("")
    : `<div class="empty"><div class="big">✓</div>No errors in the current run.</div>`;
}
$("#err-open").onclick = () => api("/api/open", { path: P.runDir + "\\errors.log" }).catch(() => toast("No errors.log yet", "the run has had no errors", "info"));
$("#err-copy").onclick = () => { navigator.clipboard.writeText(P.errors.map((e) => `${e.item}: ${e.msg}\n${e.tb}`).join("\n\n")); toast("Copied", "", "ok"); };

// ------------------------------------------------------------------ engine / settings / models
let DOCTOR = null;
async function checkEngine(quiet) {
  $("#engine-foot").textContent = "engine: checking…";
  try {
    DOCTOR = await api("/api/doctor", { engine_python: $("#eng-path").value || META.settings.engine_python });
    const miss = Object.entries(DOCTOR.packages).filter(([, v]) => !v).map(([k]) => k);
    const core = ["numpy", "sklearn", "pymatgen", "ase", "spglib"].filter((k) => !DOCTOR.packages[k]);
    $("#engine-foot").innerHTML = core.length ? `<span class="bad">engine: missing ${core.join(", ")}</span>` :
      `<span class="ok">●</span> engine ready · Python ${esc(DOCTOR.python)}${DOCTOR.packages.mace ? " · MACE" : ""}${DOCTOR.cuda ? " · GPU" : ""}`;
    $("#eng-out").innerHTML = `<div class="hint" style="margin-bottom:6px">${esc(DOCTOR.executable)} · ${esc(DOCTOR.platform)}</div>` +
      Object.entries(DOCTOR.packages).map(([k, v]) => `<div class="pkg"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span><span>${k}</span><span class="mono">${esc(v || "not installed")}</span></div>`).join("") +
      `<div class="pkg"><span class="${DOCTOR.cuda ? "ok" : "faint"}">${DOCTOR.cuda ? "✓" : "–"}</span><span>GPU (CUDA)</span><span>${esc(DOCTOR.gpu || "not available - CPU will be used")}</span></div>`;
    $("#eng-install").disabled = !miss.length; $("#eng-install").dataset.pk = miss.join(",");
    const lc = DOCTOR.lite_card;
    $("#lite-card").innerHTML = lc ? `Trained ${esc(lc.trained)} · ${esc(lc.dataset)}<br>CV accuracy metal/non-metal <b>${(100 * lc.classification_accuracy).toFixed(1)} %</b> · gap MAE <b>${lc.gap_MAE_nonmetals_eV.toFixed(2)} eV</b>` : "Not trained yet — trains automatically on first use (~2 min).";
    if (!quiet) toast("Engine checked", miss.length ? "missing: " + miss.join(", ") : "all packages present", miss.length ? "warn" : "ok");
    if ($("#v-models").classList.contains("active")) renderModels();
  } catch (e) {
    $("#engine-foot").innerHTML = `<span class="bad">engine not working</span> – see Settings`;
    $("#eng-out").innerHTML = `<div class="err-item"><b>The engine could not be started.</b><pre>${esc(e.message)}</pre><div class="hint">Pick another Python above, or run setup_engine.ps1 to create one.</div></div>`;
    if (!quiet) toast("Engine problem", e.message.slice(0, 160), "error", 9000);
  }
}
$("#eng-check").onclick = () => checkEngine(false);
$("#eng-sel").onchange = () => { $("#eng-path").value = $("#eng-sel").value; };
$("#eng-install").onclick = async () => {
  const pk = $("#eng-install").dataset.pk.split(",").map((p) => ({ sklearn: "scikit-learn", mace: "mace-torch" }[p] || p));
  if (!confirm("Install into the engine Python with pip?\n\n" + pk.join(" ") + "\n\nThis downloads packages from the internet (PyTorch is ~200 MB) and can take several minutes.")) return;
  toast("Installing…", pk.join(", "), "info", 15000);
  try { const r = await api("/api/install", { packages: pk }); toast(r.ok ? "Installed" : "Installation failed", r.ok ? "" : (r.out || "").slice(-200), r.ok ? "ok" : "error", 10000); checkEngine(true); }
  catch (e) { toast("Installation failed", e.message, "error"); }
};
$("#set-save").onclick = async () => {
  const theme = $("#theme-seg .on")?.dataset.v || "auto";
  META.settings = await api("/api/settings", { engine_python: $("#eng-path").value, output_dir: $("#set-out").value, theme });
  $("#out-dir").value = META.settings.output_dir; updateSummary(); toast("Preferences saved", "", "ok"); checkEngine(true);
};
function renderSettings() {
  const s = META.settings;
  const c = [...new Set([s.engine_python, ...META.engine_candidates].filter(Boolean))];
  $("#eng-sel").innerHTML = c.map((x) => `<option ${x === s.engine_python ? "selected" : ""}>${esc(x)}</option>`).join("");
  $("#eng-path").value = s.engine_python || ""; $("#set-out").value = s.output_dir;
  const sy = META.system;
  $("#sysinfo").innerHTML = [["CPU", esc(sy.cpu_name)], ["Cores (logical / physical)", `${sy.cpu_count} / ${sy.cpu_physical ?? "?"}`], ["Memory", (sy.ram_total_gb ?? "?") + " GB"],
    ["Operating system", esc(sy.platform)], ["App version", esc(sy.version) + (sy.frozen ? " (exe)" : " (python)")], ["Window", sy.native_window ? "native window" : "browser"],
    ["Settings file", '<span class="mono" style="font-size:11px">%USERPROFILE%\\.matscreen\\settings.json</span>']].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
}
function renderModels() {
  const t = META.tiers; const d = DOCTOR;
  const lc = d?.lite_card;
  let h = `<div class="card"><div class="card-h"><h2>Calculation levels</h2></div><div class="card-b scroll-x"><table class="tbl"><thead><tr><th>Level</th><th>Models</th><th>Typical time</th><th>Relax f<sub>max</sub></th><th>Bulk modulus</th><th>Shake test</th><th>MD</th><th>Use it for</th></tr></thead><tbody>` +
    Object.entries(t).map(([k, v]) => `<tr><td><b>${esc(v.label)}</b></td><td>${v.models.map((m) => esc(META.models[m].label)).join(", ") || "composition RF"}</td><td>${esc(v.badge)}</td><td class="num">${v.steps ? v.fmax : "–"}</td><td>${v.eos ? "✓" : "–"}</td><td>${v.rattle ? "✓" : "–"}</td><td>${v.md ? "✓" : "–"}</td>
      <td class="hint" style="white-space:normal;min-width:240px">${esc({ lite: "first pass over thousands of compositions", small: "quick structure sanity check of hundreds of files", medium: "standard screening of tens–hundreds of structures", heavy: "final ranking of a short list", ensemble: "the last few candidates before DFT" }[k])}</td></tr>`).join("") + "</tbody></table></div></div>";
  h += `<div class="grid3">`;
  h += `<div class="card"><div class="card-b"><div class="row"><h2>Lite gap model</h2><span class="grow"></span><span class="pill ${lc ? "completed" : "idle"}">${lc ? "ready" : "untrained"}</span></div>
    <p class="hint">Random Forest on 102 composition features (elemental statistics + oxidation-state / d-electron counts). Trained on 4,604 <b>experimental</b> band gaps (Matbench expt_gap).</p>
    ${lc ? kv([["Metal/non-metal accuracy", (100 * lc.classification_accuracy).toFixed(1) + " % (5-fold CV)"], ["Gap error (MAE)", lc.gap_MAE_nonmetals_eV.toFixed(2) + " eV"], ["Trees", lc.n_estimators], ["Trained", esc(lc.trained)]]) : ""}
    <p class="hint">Composition-only: two polymorphs of one formula get the same gap.</p></div></div>`;
  Object.entries(META.models).forEach(([k, m]) => {
    const cached = d?.models?.[k]?.cached;
    h += `<div class="card"><div class="card-b"><div class="row"><h2>${esc(m.label)}</h2><span class="grow"></span><span class="pill ${cached ? "completed" : "idle"}">${cached ? "on disk" : m.download ? "downloads on first use" : "not found"}</span></div>
      ${kv([["Type", "MACE equivariant message-passing interatomic potential"], ["Trained on", esc(m.trained_on)], ["Parameters", esc(m.params)], ["Size class", esc(m.size)], ["Licence", esc(m.license)]])}
      <p class="hint">Gives energies, forces and stresses (PBE-level quality) for 89 elements. Does not predict band gaps.</p></div></div>`;
  });
  h += "</div>";
  $("#models-body").innerHTML = h;
}
$("#models-refresh").onclick = () => checkEngine(false);

// ------------------------------------------------------------------ model lab
async function loadCustomModels() {
  const ms = await api("/api/custom_models", {}).catch(() => []);
  $("#lab-list").innerHTML = ms.length ? ms.map((m) => `<div class="li" style="padding:9px 12px"><div class="grow"><b>${esc(m.name)}</b><div class="hint">${esc(m.task)} · ${esc(META.algorithms[m.algorithm] || m.algorithm)} · n=${m.n} · ${m.task === "regression" ? "MAE " + fmtNum(m.MAE, 3) + " · R² " + fmtNum(m.R2, 3) : "acc " + fmtNum(m.accuracy, 3)}</div></div></div>`).join("") : '<span class="hint">No custom models yet.</span>';
  $("#custom-chips").innerHTML = ms.length ? ms.map((m) => `<span class="chip ${F.custom.some((c) => c.name === m.name) ? "on" : ""}" data-n="${esc(m.name)}" data-p="${esc(m.path)}">${esc(m.name)}</span>`).join("") : '<span class="hint">none trained yet (Model Lab)</span>';
  $$("#custom-chips .chip").forEach((c) => (c.onclick = () => {
    const on = F.custom.some((x) => x.name === c.dataset.n);
    F.custom = on ? F.custom.filter((x) => x.name !== c.dataset.n) : [...F.custom, { name: c.dataset.n, path: c.dataset.p }];
    c.classList.toggle("on", !on);
  }));
}
$("#lab-train").onclick = async () => {
  const cfg = { kind: "train", csv_path: $("#lab-csv").value.trim(), formula_column: $("#lab-fcol").value.trim(), target_column: $("#lab-tcol").value.trim(),
    task: $("#lab-task").value, algorithm: F.labAlg, cv_folds: +$("#hp-cv").value, model_name: $("#lab-name").value.trim() || $("#lab-tcol").value.trim(),
    hp: { n_estimators: +$("#hp-n").value, max_depth: $("#hp-depth").value, learning_rate: +$("#hp-lr").value, n_neighbors: +$("#hp-k").value, hidden: $("#hp-hidden").value },
    run_name: "train_" + ($("#lab-name").value.trim() || $("#lab-tcol").value.trim() || "model"), output_dir: META.settings.output_dir };
  if (!cfg.csv_path || !cfg.target_column) return toast("Choose a CSV and the target column", "", "warn");
  try { await api("/api/run", cfg); $("#lab-res").innerHTML = ""; $("#lab-parity").classList.add("hidden"); toast("Training started", "", "info"); } catch (e) { toast("Could not start", e.message, "error"); }
};
$("#lite-retrain").onclick = async () => {
  if (!confirm("Retrain the built-in Lite band-gap model (≈2–3 min)?")) return;
  try { await api("/api/run", { kind: "train", retrain_lite: true, cv_folds: 5, hp: { n_estimators: 300 }, run_name: "retrain_lite", output_dir: META.settings.output_dir }); go("monitor"); } catch (e) { toast("Could not start", e.message, "error"); }
};
function updateLab(j) {
  const p = j.progress || {};
  $("#lab-bar").style.width = (j.state === "completed" ? 100 : p.pct || 0) + "%";
  $("#lab-stage").textContent = `${j.state} · ${p.stage || ""} ${p.eta_s ? "· " + fmtTime(p.eta_s) + " left" : ""}`;
  const r = j.train_result;
  const tag = r ? (r.path || "lite") + j.run_dir : "";
  if (r && $("#lab-res").dataset.done !== tag) {
    $("#lab-res").dataset.done = tag;
    if (r.lite_card) { $("#lab-res").innerHTML = `<div class="ok">Lite model retrained: accuracy ${(100 * r.lite_card.classification_accuracy).toFixed(1)} %, MAE ${r.lite_card.gap_MAE_nonmetals_eV.toFixed(2)} eV</div>`; checkEngine(true); return; }
    $("#lab-res").innerHTML = r.task === "regression" ? kv([["MAE", fmtNum(r.MAE, 4)], ["RMSE", fmtNum(r.RMSE, 4)], ["R²", fmtNum(r.R2, 3)], ["Samples", r.n], ["Saved as", esc(r.name)]])
      : kv([["Accuracy", (100 * r.accuracy).toFixed(1) + " %"], ["Samples", r.n], ["Classes", esc(r.labels.join(", "))], ["Saved as", esc(r.name)]]);
    if (r.parity) drawParity(r.parity);
    loadCustomModels();
  }
}
function drawParity(pts) {
  const cv = $("#lab-parity"); cv.classList.remove("hidden");
  const [g, w, h] = prepCanvas(cv);
  const all = pts.flat(); const lo = Math.min(...all), hi = Math.max(...all); const m = 30;
  const X = (v) => m + (w - m - 8) * (v - lo) / (hi - lo || 1), Y = (v) => h - m - (h - m - 8) * (v - lo) / (hi - lo || 1);
  g.strokeStyle = css("--line-2"); g.beginPath(); g.moveTo(X(lo), Y(lo)); g.lineTo(X(hi), Y(hi)); g.stroke();
  g.fillStyle = css("--accent"); g.globalAlpha = 0.45;
  pts.forEach(([a, b]) => { g.beginPath(); g.arc(X(a), Y(b), 2.2, 0, 7); g.fill(); });
  g.globalAlpha = 1; g.fillStyle = css("--muted"); g.font = "11px " + css("--font");
  g.fillText("true →", w - 50, h - 8); g.fillText("predicted (cross-validated)", m, 12);
}

// ------------------------------------------------------------------ init
async function init() {
  paintIcons();
  if (new URLSearchParams(location.search).get("frameless")) $("#app").classList.add("frameless");
  let th = "auto"; try { th = localStorage.getItem("theme") || "auto"; } catch (e) { }
  META = await api("/api/meta");
  applyTheme(META.settings.theme && th === "auto" ? META.settings.theme : th);
  META.examples = META.settings.examples_dir;
  $("#out-dir").value = META.settings.output_dir;
  $("#welcome-out").textContent = META.settings.output_dir;
  $("#v-guide").innerHTML = window.GUIDE_HTML || "";
  renderStatic(); renderSettings(); applyTierDefaults(); updateSummary(); renderResults(); renderErrors();
  loadCustomModels();
  setInterval(poll, 800); poll();
  checkEngine(true);
}
init().catch((e) => { document.body.innerHTML = `<pre style="padding:30px">MatScreen could not start: ${esc(e.message)}</pre>`; });
