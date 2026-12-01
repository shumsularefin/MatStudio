/* MatScreen Studio — Models & 8-Category Materials AI Capabilities view */
"use strict";

(() => {
  const { $, $$, esc, kv, registerView } = window.Core;
  const store = window.Store;
  let activeCat = "all";

  function kindBadge(kind) {
    if (kind.includes("Checkpoint")) return "completed";
    if (kind.includes("Collection")) return "running";
    if (kind.includes("Architecture")) return "paused";
    return "idle";
  }

  function renderModels() {
    const META = store.META;
    const d = store.DOCTOR;
    if (!META || !$("#models-body")) return;
    const t = META.tiers;
    const lc = d?.lite_card;
    const pkgs = d?.packages || {};
    const tierUse = {
      lite: "first pass over thousands of compositions",
      small: "quick structure sanity check of hundreds of files",
      medium: "standard screening of tens–hundreds of structures",
      heavy: "final ranking of a short list",
      ensemble: "the last few candidates before DFT",
    };

    let h = `<div class="card"><div class="card-h"><h2>Calculation levels</h2></div><div class="card-b scroll-x"><table class="tbl"><thead><tr><th>Level</th><th>Models</th><th>Typical time</th><th>Relax f<sub>max</sub></th><th>Bulk modulus</th><th>Shake test</th><th>MD</th><th>Use it for</th></tr></thead><tbody>` +
      Object.entries(t).map(([k, v]) => `<tr><td><b>${esc(v.label)}</b></td><td>${v.models.map((m) => esc(META.models[m].label)).join(", ") || "composition RF"}</td><td>${esc(v.badge)}</td><td class="num">${v.steps ? v.fmax : "–"}</td><td>${v.eos ? "✓" : "–"}</td><td>${v.rattle ? "✓" : "–"}</td><td>${v.md ? "✓" : "–"}</td>
        <td class="hint" style="white-space:normal;min-width:240px">${esc(tierUse[k] || "")}</td></tr>`).join("") + "</tbody></table></div></div>";

    h += `<div class="grid3">`;
    h += `<div class="card"><div class="card-b"><div class="row"><h2>Lite gap model</h2><span class="grow"></span><span class="pill ${lc ? "completed" : "idle"}">${lc ? "ready" : "untrained"}</span></div>
      <p class="hint">Random Forest on 102 composition features (elemental statistics + oxidation-state / d-electron counts). Trained on 4,604 <b>experimental</b> band gaps (Matbench expt_gap).</p>
      ${lc ? kv([["Metal/non-metal accuracy", (100 * lc.classification_accuracy).toFixed(1) + " % (5-fold CV)"], ["Gap error (MAE)", lc.gap_MAE_nonmetals_eV.toFixed(2) + " eV"], ["Trees", lc.n_estimators], ["Trained", esc(lc.trained)]]) : ""}
      <p class="hint">Composition-only: two polymorphs of one formula get the same gap.</p></div></div>`;

    Object.entries(META.models).forEach(([k, m]) => {
      const cached = d?.models?.[k]?.cached;
      const pillTitle = cached
        ? "Model weights are cached locally on disk (works offline)."
        : m.download
          ? "Not cached on disk yet — automatically downloads (~200 MB) the first time you run a job with this model."
          : "Model weights not found on disk.";
      h += `<div class="card"><div class="card-b"><div class="row"><h2>${esc(m.label)}</h2><span class="grow"></span><span class="pill ${cached ? "completed" : "idle"}" title="${esc(pillTitle)}">${cached ? "on disk" : m.download ? "downloads on first use" : "not found"}</span></div>
        ${kv([["Type", "Pretrained Checkpoint (MACE)"], ["Trained on", esc(m.trained_on)], ["Parameters", esc(m.params)], ["Size class", esc(m.size)], ["Licence", esc(m.license)]])}
        <p class="hint">Gives energies, forces and stresses (PBE-level quality) for 89 elements. Does not predict band gaps.</p></div></div>`;
    });
    h += "</div>";

    const cats = META.capability_categories || [];
    const caps = META.capabilities_44 || [];
    if (cats.length && caps.length) {
      const shown = activeCat === "all" ? caps : caps.filter((c) => c.category === activeCat);
      h += `<div class="card"><div class="card-h"><div><h2>Materials AI Architecture (8 Categories · ${caps.length} Capabilities)</h2>
        <div class="sub">Distinguishes pretrained checkpoints, neural architectures, property collections, and physics/DFT packages.</div></div></div>
        <div class="card-b stack">
          <div class="row wrap" id="cap-cat-bar">
            <button type="button" class="chip ${activeCat === "all" ? "on" : ""}" data-cat="all">All (${caps.length})</button>
            ${cats.map((c) => `<button type="button" class="chip ${activeCat === c.id ? "on" : ""}" data-cat="${esc(c.id)}" title="${esc(c.desc)}">${esc(c.id)}. ${esc(c.name)}</button>`).join("")}
          </div>
          <div class="grid2">
            ${shown.map((c) => {
              const pkgVer = c.package ? pkgs[c.package] : null;
              const statusTxt = pkgVer ? `installed (${pkgVer})` : c.package ? "optional pkg" : "external / DFT";
              const statusCls = pkgVer ? "completed" : "idle";
              return `<div class="card" style="box-shadow:none"><div class="card-b">
                <div class="row wrap" style="gap:6px">
                  <span class="mono faint">#${String(c.num).padStart(2, "0")}</span>
                  <h2 style="font-size:14px">${esc(c.name)}</h2>
                  <span class="grow"></span>
                  <span class="pill ${kindBadge(c.kind)}">${esc(c.kind)}</span>
                  <span class="pill ${statusCls}">${esc(statusTxt)}</span>
                </div>
                ${kv([
                  ["Category", `${esc(c.category)}. ${esc((cats.find((x) => x.id === c.category) || {}).name || "")}`],
                  ["Inputs", esc(c.inputs)],
                  ["Outputs", esc(c.outputs)],
                  ["Trained on", esc(c.trained_on)],
                  ["Licence", esc(c.license)],
                  ["Compute", esc(c.compute)],
                  ["Module", c.module ? `<span class="mono">${esc(c.module)}</span>` : "–"],
                ])}
              </div></div>`;
            }).join("")}
          </div>
        </div></div>`;
    }

    $("#models-body").innerHTML = h;
    $$("#cap-cat-bar button[data-cat]").forEach((btn) => {
      btn.onclick = () => {
        activeCat = btn.dataset.cat;
        renderModels();
      };
    });
  }

  store.on("doctor:updated", () => {
    if ($("#v-models")?.classList.contains("active")) renderModels();
  });

  registerView({
    id: "models",
    label: "Models",
    icon: "cube",
    group: "TOOLS",
    render() {
      $("#models-refresh").onclick = () => store.emit("engine:check", { quiet: false });
    },
    onActivate() {
      renderModels();
    },
  });
})();
