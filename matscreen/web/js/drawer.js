/* MatScreen Studio — Material detail drawer + Extra properties */
"use strict";

(() => {
  const { $, $$, esc, fmtNum, api, toast, kv } = window.Core;
  const store = window.Store;

  const KNOWN_KEYS = new Set([
    "name", "formula", "reduced_formula", "rank", "status", "error", "warnings", "scores", "mlip", "flags",
    "e_class", "e_class_note", "class_confidence", "gap_eV", "gap_std_eV", "gap_if_nonmetal_eV", "p_metal",
    "SQ_efficiency_pct", "chi_eV", "CBM_vac_eV", "VBM_vac_eV",
    "family", "family_label", "dimensionality", "layer_formulas", "spacegroup", "input_spacegroup", "sg_number",
    "a", "b", "c", "alpha", "beta", "gamma", "V_atom", "density", "natoms", "E_atom", "fmax", "pressure_GPa", "structure_source",
    "polymorph_ranking", "tolerance_t", "octahedral_mu", "bartel_tau", "perovskite_prob_tau", "A_site", "B_site",
    "stability_score", "B_GPa", "rattle_stable", "md_stable", "V_spread_pct", "B_spread_GPa",
    "cif", "input_file",
  ]);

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

  function pluginOutputMeta() {
    const map = {};
    const plugins = store.META?.plugins;
    if (!plugins) return map;
    const list = Array.isArray(plugins) ? plugins : Object.values(plugins);
    list.forEach((pl) => {
      Object.entries(pl.outputs || {}).forEach(([k, meta]) => {
        const [label, unit] = Array.isArray(meta) ? meta : [String(meta), ""];
        map[k] = { label, unit: unit || "" };
      });
    });
    return map;
  }

  function formatExtraVal(v, unit) {
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (typeof v === "number") return esc(fmtNum(v, 4)) + (unit ? ` ${esc(unit)}` : "");
    if (Array.isArray(v)) {
      if (!v.length) return "–";
      return esc(v.map((x) => (typeof x === "number" ? fmtNum(x, 3) : String(x))).join(", "));
    }
    if (v && typeof v === "object") {
      return `<code class="mono" style="font-size:11px;word-break:break-all">${esc(JSON.stringify(v))}</code>`;
    }
    return esc(v) + (unit ? ` ${esc(unit)}` : "");
  }

  function renderExtraProperties(r) {
    const outMeta = pluginOutputMeta();
    const extraKeys = Object.keys(r)
      .filter((k) => !KNOWN_KEYS.has(k) && r[k] !== null && r[k] !== undefined && r[k] !== "")
      .sort();
    if (!extraKeys.length) return "";
    const pairs = extraKeys.map((k) => {
      const m = outMeta[k];
      const lbl = m ? esc(m.label) : esc(k.replace(/_/g, " "));
      return [`<span title="${esc(k)}">${lbl}</span>`, formatExtraVal(r[k], m?.unit)];
    });
    return `<div class="sec-t">Extra properties</div>` + kv(pairs);
  }

  let activeViewer = null;

  function ensureViewer3D() {
    if (window.MatViewer3D) return Promise.resolve(window.MatViewer3D);
    return new Promise((resolve, reject) => {
      const existing = document.querySelector('script[data-mv3d]');
      if (existing) {
        existing.addEventListener("load", () => resolve(window.MatViewer3D));
        existing.addEventListener("error", () => reject(new Error("Failed to load viewer3d.js")));
        return;
      }
      const s = document.createElement("script");
      s.src = "js/viewer3d.js";
      s.dataset.mv3d = "1";
      s.onload = () => resolve(window.MatViewer3D);
      s.onerror = () => reject(new Error("Failed to load viewer3d.js"));
      document.head.appendChild(s);
    });
  }

  function cifApiUrl(path) {
    return `/api/file?path=${encodeURIComponent(path)}`;
  }

  function closeDrawer() {
    if (activeViewer) {
      activeViewer.destroy();
      activeViewer = null;
    }
    $("#drawer").classList.remove("open");
    store.emit("drawer:select", null);
  }

  function openDrawer(r) {
    if (!r) return;
    if (activeViewer) {
      activeViewer.destroy();
      activeViewer = null;
    }
    store.emit("drawer:select", r);
    const META = store.META;
    const RES = store.RES;
    const apps = RES.cfg?.applications || [];
    $("#dr-head").innerHTML = `<div class="row" style="gap:8px"><h2 style="font-size:18px">${esc(r.name)}</h2>${r.status === "error" ? '<span class="pill error">error</span>' : `<span class="pill ${(r.e_class || "").toLowerCase()}">${esc(r.e_class)}</span>`}</div>
      <div class="mono muted" style="margin-top:3px">${esc(r.reduced_formula || r.formula || "")}${r.rank ? ` · rank #${r.rank}` : ""}</div>`;

    let h = "";
    if (r.status === "error") h += `<div class="err-item"><b>${esc(r.error)}</b><div class="hint">Full trace in the Error Log.</div></div>`;
    if ((r.warnings || []).length) h += `<div class="sec-t">Warnings</div><ul class="warnbox">${r.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`;
    if (r.scores && apps.length) {
      h += `<div class="sec-t">Application scores</div>`;
      h += apps.map((a) => {
        const s = r.scores[a];
        if (!s || s.score === null) return "";
        return `<div style="margin-bottom:10px"><div class="row"><b>${esc(META.applications[a]?.name || a)}</b><span class="grow"></span><b>${s.score}</b>/100</div>
          <div class="bar ${s.score > 66 ? "green" : ""}" style="height:6px;margin:5px 0"><i style="width:${s.score}%"></i></div><ul class="why">${s.why.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>`;
      }).join("");
    }
    if (r.gap_eV !== undefined) {
      h += `<div class="sec-t">Electronic</div>` + kv([
        ["Classification", `${esc(r.e_class)} <span class="faint">(confidence ${(100 * r.class_confidence).toFixed(0)} %)</span>`],
        ["Band gap", `${fmtNum(r.gap_eV, 2)} ± ${fmtNum(r.gap_std_eV, 2)} eV`],
        ["Gap if non-metal", `${fmtNum(r.gap_if_nonmetal_eV, 2)} eV`],
        ["P(metal)", fmtNum(r.p_metal, 3)],
        ["SQ efficiency limit", r.SQ_efficiency_pct ? r.SQ_efficiency_pct + " %" : "–"],
        ["Mulliken χ", r.chi_eV + " eV"],
      ]) + `<div style="margin-top:10px">${bandSVG(r)}</div>`;
    }
    const relaxedPath = r.cif ? (RES.runDir ? `${RES.runDir.replace(/[\\\/]+$/, "")}\\${r.cif.replace(/^[\\\/]+/, "")}` : r.cif) : null;
    const relaxedUrl = relaxedPath ? cifApiUrl(relaxedPath) : null;
    const inputUrl = r.input_file && /\.cif$/i.test(r.input_file) ? cifApiUrl(r.input_file) : null;
    const initialUrl = relaxedUrl || inputUrl;

    h += `<div class="sec-t">Structure</div>`;
    if (initialUrl) {
      if (relaxedUrl && inputUrl) {
        h += `<div class="row" style="margin-bottom:8px"><div class="seg" id="dr-cif-seg"><button type="button" data-v="relaxed" class="on">Relaxed</button><button type="button" data-v="input">Input</button></div></div>`;
      }
      h += `<div id="dr-viewer" style="margin-bottom:12px"></div>`;
    } else {
      h += `<div class="hint" style="margin-bottom:10px;padding:10px 12px;border:1px dashed var(--line-2);border-radius:10px">3D preview unavailable (no CIF structure for this entry).</div>`;
    }
    h += kv([
      ["Family", esc(r.family_label)],
      ["Dimensionality", esc(r.dimensionality)],
      ["Layers", r.layer_formulas ? esc(r.layer_formulas.join(" / ")) : null],
      ["Space group", r.spacegroup ? `${esc(r.input_spacegroup ? r.input_spacegroup + " → " : "")}${esc(r.spacegroup)} (#${r.sg_number})` : null],
      ["Lattice a, b, c", r.a ? `${fmtNum(r.a, 4)}, ${fmtNum(r.b, 4)}, ${fmtNum(r.c, 4)} Å` : null],
      ["Angles α, β, γ", r.alpha ? `${r.alpha}°, ${r.beta}°, ${r.gamma}°` : null],
      ["Volume / atom", r.V_atom ? r.V_atom + " Å³" : null],
      ["Density", r.density ? r.density + " g/cm³" : null],
      ["Atoms in cell", r.natoms],
      ["Energy", r.E_atom ? r.E_atom + " eV/atom" : null],
      ["Residual force / pressure", r.fmax !== undefined ? `${fmtNum(r.fmax, 4)} eV/Å · ${fmtNum(r.pressure_GPa, 3)} GPa` : null],
      ["Structure source", esc(r.structure_source)],
    ]);
    if (r.polymorph_ranking) {
      h += `<div class="sec-t">Polymorph search (meV / formula unit)</div>` +
        kv(Object.entries(r.polymorph_ranking).sort((a, b) => a[1] - b[1]).map(([p, e]) => [p, e === 0 ? "<b>0 (lowest)</b>" : "+" + e]));
    }
    if (r.tolerance_t !== undefined && r.tolerance_t !== null) {
      h += `<div class="sec-t">Perovskite descriptors</div>` + kv([
        ["Goldschmidt t", r.tolerance_t],
        ["Octahedral factor μ", r.octahedral_mu],
        ["Bartel τ (< 4.18 = perovskite)", r.bartel_tau],
        ["P(perovskite) from τ", r.perovskite_prob_tau],
        ["A / B site", `${esc(r.A_site)} / ${esc(r.B_site)}`],
      ]);
    }
    h += `<div class="sec-t">Stability &amp; mechanics</div>` + kv([
      ["Stability score", r.stability_score],
      ["Bulk modulus", r.B_GPa ? fmtNum(r.B_GPa, 1) + " GPa" : null],
      ["Shake test", r.rattle_stable === undefined ? null : r.rattle_stable ? "✓ stays in its minimum" : "✗ finds a lower-symmetry structure"],
      ["MD test", r.md_stable === undefined ? null : r.md_stable ? "✓ stable" : "✗ large displacements"],
      ["Model volume spread", r.V_spread_pct !== undefined ? r.V_spread_pct + " %" : null],
      ["Model B spread", r.B_spread_GPa !== undefined ? r.B_spread_GPa + " GPa" : null],
    ]);
    if (r.mlip && Object.keys(r.mlip).length) {
      h += `<div class="sec-t">Per model</div><div class="scroll-x"><table class="tbl" style="font-size:12px"><thead><tr><th>Model</th><th class="num">E (eV/at)</th><th class="num">V/at</th><th>SG</th><th class="num">B</th><th class="num">steps</th></tr></thead><tbody>` +
        Object.entries(r.mlip).map(([m, d]) => `<tr><td>${esc(META.models[m]?.label || m)}</td><td class="num">${fmtNum(d.E_atom, 4)}</td><td class="num">${fmtNum(d.V_atom, 3)}</td><td>${esc(d.spacegroup)}</td><td class="num">${fmtNum(d.B_GPa, 1)}</td><td class="num">${d.steps}${d.converged ? "" : "!"}</td></tr>`).join("") + "</tbody></table></div>";
    }
    const fl = r.flags || {};
    h += `<div class="sec-t">Composition</div>` + kv([
      ["Oxidation states", fl.oxidation_states ? Object.entries(fl.oxidation_states).map(([e, q]) => `${e}<sup>${q > 0 ? "+" : ""}${q}</sup>`).join(" ") : "none found"],
      ["Open-shell (magnetic) ions", (fl.magnetic_ions || []).join(", ") || "none"],
      ["d⁰ cations", (fl.d0_cations || []).join(", ") || "none"],
      ["Toxic", (fl.toxic || []).join(", ") || "none"],
      ["Rare / precious", (fl.precious || []).join(", ") || "none"],
      ["Mean atomic mass", fl.mean_atomic_mass],
    ]);

    h += renderExtraProperties(r);

    h += `<div class="sec-t">Files</div><div class="row">` +
      (r.cif ? `<button class="btn sm" data-open="${esc(RES.runDir + "\\" + r.cif)}">Relaxed CIF</button>` : "") +
      (r.input_file ? `<button class="btn sm" data-open="${esc(r.input_file)}">Input file</button>` : "") +
      `<button class="btn sm" id="dr-copy">Copy JSON</button></div>`;

    $("#dr-body").innerHTML = h;
    $$("#dr-body [data-open]").forEach((b) => (b.onclick = () => api("/api/open", { path: b.dataset.open }).catch((e) => toast("Cannot open", e.message, "error"))));
    $("#dr-copy").onclick = () => { navigator.clipboard.writeText(JSON.stringify(r, null, 1)); toast("Copied", "", "ok"); };
    const viewerEl = $("#dr-viewer");
    if (viewerEl && initialUrl) {
      const safeName = (r.name || "structure").replace(/[^\w.-]+/g, "_");
      ensureViewer3D().then((mv) => {
        if (!$("#dr-viewer")) return;
        activeViewer = mv.mount(viewerEl, initialUrl, { filename: `${safeName}.cif` });
        const seg = $("#dr-cif-seg");
        if (seg && activeViewer) {
          $$("button", seg).forEach((btn) => {
            btn.onclick = () => {
              $$("button", seg).forEach((x) => x.classList.toggle("on", x === btn));
              const nextUrl = btn.dataset.v === "input" ? inputUrl : relaxedUrl;
              activeViewer.setCif(nextUrl);
            };
          });
        }
      }).catch((e) => {
        if (viewerEl) viewerEl.innerHTML = `<div class="hint">${esc(e.message)}</div>`;
      });
    }
    $("#drawer").classList.add("open");
  }

  store.on("drawer:open", openDrawer);
  store.on("ui:escape", closeDrawer);
  store.on("app:ready", () => {
    if ($("#dr-close")) $("#dr-close").onclick = closeDrawer;
  });
})();
