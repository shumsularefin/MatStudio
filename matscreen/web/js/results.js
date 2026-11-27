/* MatScreen Studio — Results table & charts view */
"use strict";

(() => {
  const { $, $$, esc, fmtNum, api, toast, registerView } = window.Core;
  const store = window.Store;

  const BASE_COLS = [
    ["rank", "#", 1], ["name", "Material"], ["formula", "Formula"], ["score", "Score"], ["e_class", "Class"], ["gap_eV", "Gap (eV)", 1],
    ["p_metal", "P(metal)", 1], ["family_label", "Family"], ["spacegroup", "Space group"], ["a", "a (Å)", 1], ["b", "b (Å)", 1], ["c", "c (Å)", 1],
    ["density", "ρ (g/cm³)", 1], ["B_GPa", "B (GPa)", 1], ["stability_score", "Stability", 1], ["SQ_efficiency_pct", "SQ limit %", 1],
    ["tolerance_t", "t", 1], ["CBM_vac_eV", "CBM (eV)", 1], ["VBM_vac_eV", "VBM (eV)", 1], ["time_s", "Time (s)", 1], ["warnings", "⚠"],
  ];

  const MIN_BETTER = new Set(["E_hull_eV_atom", "Ef_eV_atom", "time_s", "p_metal"]);

  let SORT = { k: "score", dir: -1 };
  let FILTER = "all";
  let SEL = null;
  let SUBTAB = "table";
  let LAST_VIEW = [];
  let resizeTimer = null;

  function activeCols(rows) {
    const cols = [...BASE_COLS];
    const seen = new Set(cols.map((c) => c[0]));
    const plugins = store.META?.plugins;
    if (plugins && rows.length) {
      const list = Array.isArray(plugins) ? plugins : Object.values(plugins);
      list.forEach((pl) => {
        Object.entries(pl.outputs || {}).forEach(([k, meta]) => {
          if (seen.has(k)) return;
          if (rows.some((r) => r[k] !== undefined && r[k] !== null)) {
            const [lbl, unit] = Array.isArray(meta) ? meta : [String(meta), ""];
            const isNum = rows.some((r) => typeof r[k] === "number");
            cols.splice(cols.length - 2, 0, [k, unit ? `${lbl} (${unit})` : lbl, isNum ? 1 : 0]);
            seen.add(k);
          }
        });
      });
    }
    return cols;
  }

  function scoreOf(r) {
    const a = $("#res-app")?.value || (store.RES.cfg?.applications || [])[0];
    return r.scores?.[a]?.score ?? null;
  }

  function metricVal(r, k) {
    if (k === "score") return scoreOf(r);
    const v = r?.[k];
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  }

  function numericMetrics(rows, cols) {
    const out = [];
    const seen = new Set();
    cols.forEach(([k, label, isNum]) => {
      if (k === "rank" || k === "warnings") return;
      if (k === "score" || isNum || rows.some((r) => typeof r[k] === "number")) {
        if (!seen.has(k) && rows.some((r) => metricVal(r, k) !== null)) {
          out.push({ k, label });
          seen.add(k);
        }
      }
    });
    rows.forEach((r) => {
      Object.keys(r || {}).forEach((k) => {
        if (seen.has(k) || k === "rank") return;
        if (typeof r[k] === "number" && Number.isFinite(r[k])) {
          out.push({ k, label: k });
          seen.add(k);
        }
      });
    });
    return out;
  }

  function ensureChartsLib(cb) {
    if (window.MatCharts) return cb(window.MatCharts);
    let el = document.querySelector('script[data-matcharts="1"]');
    if (!el) {
      el = document.createElement("script");
      el.src = "js/charts.js";
      el.dataset.matcharts = "1";
      document.head.appendChild(el);
    }
    el.addEventListener("load", () => { if (window.MatCharts) cb(window.MatCharts); }, { once: true });
  }

  function ensureChartsUI() {
    const viewEl = $("#v-results");
    if (!viewEl) return;

    if (!$("#res-subtabs")) {
      const appSel = $("#res-app");
      const bar = appSel?.parentElement;
      if (bar) {
        const seg = document.createElement("div");
        seg.id = "res-subtabs";
        seg.className = "seg";
        seg.innerHTML = `<button type="button" data-tab="table" class="on">Table</button><button type="button" data-tab="charts">Charts</button>`;
        bar.insertBefore(seg, appSel.previousElementSibling || appSel);
        $$("button", seg).forEach((btn) => {
          btn.onclick = () => {
            SUBTAB = btn.dataset.tab;
            $$("button", seg).forEach((b) => b.classList.toggle("on", b.dataset.tab === SUBTAB));
            syncSubtabVisibility();
            if (SUBTAB === "charts") renderCharts(LAST_VIEW);
          };
        });
      }
    }

    if (!$("#res-charts-panel")) {
      const tblWrap = $("#res-table")?.closest(".tbl-wrap");
      if (tblWrap) {
        const panel = document.createElement("div");
        panel.id = "res-charts-panel";
        panel.className = "stack hidden";
        panel.innerHTML = `
          <div class="card">
            <div class="card-h" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
              <h2>Pareto Scatter</h2>
              <div class="row">
                <span class="hint">X</span>
                <select class="input" id="rc-x" style="width:155px"></select>
                <select class="input" id="rc-xsense" style="width:72px"><option value="max">Max</option><option value="min">Min</option></select>
                <span class="hint">Y</span>
                <select class="input" id="rc-y" style="width:155px"></select>
                <select class="input" id="rc-ysense" style="width:72px"><option value="max">Max</option><option value="min">Min</option></select>
                <span class="hint">Color</span>
                <select class="input" id="rc-color" style="width:130px">
                  <option value="e_class">Class</option>
                  <option value="family_label">Family</option>
                  <option value="">None</option>
                </select>
              </div>
            </div>
            <div class="card-b"><canvas id="rc-scatter" height="290"></canvas></div>
          </div>
          <div class="grid2">
            <div class="card">
              <div class="card-h" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
                <h2>Distribution</h2>
                <div class="row">
                  <select class="input" id="rc-hist-k" style="width:160px"></select>
                  <select class="input" id="rc-hist-bins" style="width:88px">
                    <option value="0">Auto bins</option>
                    <option value="8">8 bins</option>
                    <option value="12">12 bins</option>
                    <option value="20">20 bins</option>
                  </select>
                </div>
              </div>
              <div class="card-b"><canvas id="rc-hist" height="250"></canvas></div>
            </div>
            <div class="card">
              <div class="card-h" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
                <h2 id="rc-prev-title">E-V / Parity Preview</h2>
                <div class="row">
                  <select class="input" id="rc-prev-mode" style="width:170px">
                    <option value="ev">E-V Curve</option>
                    <option value="parity">ML vs DFT Parity</option>
                  </select>
                </div>
              </div>
              <div class="card-b">
                <canvas id="rc-line" height="250"></canvas>
                <div class="hint" id="rc-prev-note" style="margin-top:6px"></div>
              </div>
            </div>
          </div>`;
        tblWrap.insertAdjacentElement("afterend", panel);

        ["#rc-x", "#rc-xsense", "#rc-y", "#rc-ysense", "#rc-color", "#rc-hist-k", "#rc-hist-bins", "#rc-prev-mode"]
          .forEach((id) => {
            const el = $(id);
            if (el) el.onchange = () => {
              if (id === "#rc-xsense" || id === "#rc-ysense") el.dataset.user = "1";
              renderCharts(LAST_VIEW);
            };
          });
      }
    }
    syncSubtabVisibility();
  }

  function syncSubtabVisibility() {
    const tblWrap = $("#res-table")?.closest(".tbl-wrap");
    const panel = $("#res-charts-panel");
    if (tblWrap) tblWrap.classList.toggle("hidden", SUBTAB === "charts");
    if (panel) panel.classList.toggle("hidden", SUBTAB !== "charts");
  }

  function fillSelect(sel, items, preferred) {
    if (!sel) return null;
    const prev = sel.value;
    sel.innerHTML = items.map((m) => `<option value="${esc(m.k)}">${esc(m.label)}</option>`).join("");
    const pick = items.some((m) => m.k === prev) ? prev : (items.find((m) => preferred.includes(m.k))?.k || items[0]?.k || "");
    if (pick) sel.value = pick;
    return pick;
  }

  function extractEVCurve(rows) {
    const target = SEL && rows.includes(SEL) ? SEL : rows[0];
    if (!target) return { series: [], note: "No material selected." };

    const rawEos = target.eos || target.eos_curve || target.ev_curve || (() => {
      const m = target.mlip && Object.values(target.mlip).find((x) => x && (x.eos || x.ev_curve));
      return m?.eos || m?.ev_curve || null;
    })();

    if (Array.isArray(rawEos) && rawEos.length >= 2) {
      const pts = rawEos.map((p) => Array.isArray(p) ? { x: p[0], y: p[1] } : { x: p.V ?? p.volume ?? p.x, y: p.E ?? p.energy ?? p.y });
      return { series: [{ name: target.name || "E-V", data: pts }], note: `EOS curve for ${target.name || target.formula || "candidate"}.` };
    }
    if (rawEos && Array.isArray(rawEos.V) && Array.isArray(rawEos.E)) {
      const pts = rawEos.V.map((v, i) => ({ x: v, y: rawEos.E[i] }));
      return { series: [{ name: target.name || "E-V", data: pts }], note: `EOS curve for ${target.name || target.formula || "candidate"}.` };
    }

    const vol = typeof target.volume === "number" ? target.volume : (target.a && target.b && target.c ? target.a * target.b * target.c : null);
    const B = typeof target.B_GPa === "number" ? target.B_GPa : null;
    if (vol && B) {
      const pts = [];
      const k = (B / 160.21766) * vol; // eV conversion factor for quadratic preview around V0
      for (let f = 0.9; f <= 1.101; f += 0.025) {
        const v = vol * f;
        const dv = (v - vol) / vol;
        pts.push({ x: +v.toFixed(2), y: +(0.5 * k * dv * dv).toFixed(4) });
      }
      return {
        series: [{ name: `${target.name || "Candidate"} (est.)`, data: pts }],
        note: `Estimated harmonic ΔE(V) around V₀=${fmtNum(vol, 1)} Å³ from B=${fmtNum(B, 1)} GPa (click any scatter/table row to switch).`,
      };
    }
    return { series: [], note: "No EOS curve or bulk modulus data in this run." };
  }

  function extractParity(rows) {
    const pairs = [
      ["gap_eV", "dft_gap_eV", "Gap (eV)"],
      ["Ef_eV_atom", "dft_Ef_eV_atom", "Ef (eV/atom)"],
      ["E_hull_eV_atom", "dft_E_hull_eV_atom", "E_hull (eV/atom)"],
      ["B_GPa", "dft_B_GPa", "B (GPa)"],
    ];
    for (const [mlK, dftK, lbl] of pairs) {
      const pts = rows
        .filter((r) => typeof r[mlK] === "number" && typeof r[dftK] === "number")
        .map((r) => ({ x: r[dftK], y: r[mlK], label: r.name || r.formula }));
      if (pts.length) {
        return {
          series: [{ name: lbl, data: pts, scatterOnly: true }],
          xLabel: `DFT ${lbl}`,
          yLabel: `ML ${lbl}`,
          note: `${pts.length} materials with DFT vs ML ${lbl}.`,
        };
      }
    }
    const pts = rows
      .filter((r) => typeof r.gap_eV === "number" && typeof r.SQ_efficiency_pct === "number")
      .map((r) => ({ x: r.gap_eV, y: r.gap_eV, label: r.name || r.formula }));
    return {
      series: [],
      xLabel: "DFT",
      yLabel: "ML",
      note: pts.length ? "No DFT columns (dft_*) loaded yet — import VASP/DFT results to view parity." : "No DFT vs ML pairs found.",
    };
  }

  function renderCharts(rows) {
    ensureChartsUI();
    if (SUBTAB !== "charts") return;
    ensureChartsLib((MatCharts) => {
      const cols = activeCols(rows);
      const metrics = numericMetrics(rows, cols);
      const labelOf = (k) => metrics.find((m) => m.k === k)?.label || k;

      const xK = fillSelect($("#rc-x"), metrics, ["stability_score", "gap_eV", "B_GPa"]);
      const yK = fillSelect($("#rc-y"), metrics, ["score", "SQ_efficiency_pct", "E_hull_eV_atom"]);
      const histK = fillSelect($("#rc-hist-k"), metrics, ["gap_eV", "score", "B_GPa"]);

      if (!$("#rc-xsense").dataset.user && xK) $("#rc-xsense").value = MIN_BETTER.has(xK) ? "min" : "max";
      if (!$("#rc-ysense").dataset.user && yK) $("#rc-ysense").value = MIN_BETTER.has(yK) ? "min" : "max";

      const colorKey = $("#rc-color")?.value || null;
      const scatterPts = rows.map((r) => ({
        x: metricVal(r, xK),
        y: metricVal(r, yK),
        label: r.name || r.formula,
        [colorKey]: colorKey ? r[colorKey] : undefined,
        _row: r,
      }));
      MatCharts.scatter($("#rc-scatter"), scatterPts, {
        xLabel: labelOf(xK),
        yLabel: labelOf(yK),
        colorKey,
        paretoFront: true,
        paretoSense: [$("#rc-xsense")?.value || "max", $("#rc-ysense")?.value || "max"],
        onClick: (pt) => { if (pt?._row) store.emit("drawer:open", pt._row); },
      });

      const histVals = rows.map((r) => metricVal(r, histK));
      const bins = Number($("#rc-hist-bins")?.value || 0);
      MatCharts.histogram($("#rc-hist"), histVals, { xLabel: labelOf(histK), bins });

      const mode = $("#rc-prev-mode")?.value || "ev";
      if (mode === "parity") {
        $("#rc-prev-title").textContent = "ML vs DFT Parity";
        const p = extractParity(rows);
        MatCharts.line($("#rc-line"), p.series, { xLabel: p.xLabel, yLabel: p.yLabel, parity: true });
        $("#rc-prev-note").textContent = p.note;
      } else {
        $("#rc-prev-title").textContent = "E-V Curve Preview";
        const ev = extractEVCurve(rows);
        MatCharts.line($("#rc-line"), ev.series, { xLabel: "Volume (Å³)", yLabel: "ΔE (eV)" });
        $("#rc-prev-note").textContent = ev.note;
      }
    });
  }

  function renderResults() {
    const META = store.META;
    const RES = store.RES;
    if (!META || !$("#res-table")) return;
    ensureChartsUI();
    const rows = RES.rows || [];
    const cols = activeCols(rows);

    $("#nb-res").classList.toggle("hidden", !rows.length);
    $("#nb-res").textContent = rows.length;
    ["#res-csv", "#res-report", "#res-dir"].forEach((b) => ($(b).disabled = !RES.runDir || RES.live));
    $("#res-dir").disabled = !RES.runDir;

    const apps = RES.cfg?.applications || [];
    const sel = $("#res-app").value;
    $("#res-app").innerHTML = apps.map((a) => `<option value="${a}">${esc(META.applications[a]?.name || a)}</option>`).join("");
    if (apps.includes(sel)) $("#res-app").value = sel;
    $("#res-sub").innerHTML = RES.runDir
      ? `${RES.live ? '<span class="pill running"><span class="dot"></span>live</span> ' : ""}<span class="mono" style="font-size:11.5px">${esc(RES.runDir)}</span>`
      : "Nothing loaded yet.";

    const ok = rows.filter((r) => r.status === "ok");
    const cnt = (k) => ok.filter((r) => r.e_class === k).length;
    const best = [...ok].sort((a, b) => (scoreOf(b) ?? -1) - (scoreOf(a) ?? -1))[0];
    $("#res-cards").innerHTML = rows.length ? [
      ["Materials", rows.length, `${rows.length - ok.length} errors`],
      ["Metals / conductors", cnt("Metal"), "gap ≈ 0"],
      ["Semiconductors", cnt("Semiconductor"), `gap ${META.global_params.metal_cut.default}–${(RES.cfg?.global_params?.semi_max ?? 4)} eV`],
      ["Insulators", cnt("Insulator"), best && scoreOf(best) !== null ? `best: ${best.name} (${scoreOf(best)})` : "wide gap"],
    ].map(([k, v, s]) => `<div class="card stat"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${esc(s)}</div></div>`).join("") : "";

    $("#res-filter").innerHTML = ["all", "Metal", "Semiconductor", "Insulator", "error"]
      .map((f) => `<span class="chip ${FILTER === f ? "on" : ""}" data-f="${f}">${f === "all" ? "All" : f === "error" ? "Errors" : f + "s"}</span>`).join("");
    $$("#res-filter .chip").forEach((c) => (c.onclick = () => { FILTER = c.dataset.f; renderResults(); }));

    const q = $("#res-q").value.toLowerCase();
    const view = rows.filter((r) =>
      (FILTER === "all" || (FILTER === "error" ? r.status === "error" : r.e_class === FILTER)) &&
      (!q || [r.name, r.formula, r.reduced_formula, r.family_label, r.spacegroup, r.e_class].join(" ").toLowerCase().includes(q))
    );
    const key = (r) => (SORT.k === "score" ? scoreOf(r) : SORT.k === "warnings" ? (r.warnings || []).length : r[SORT.k]);
    view.sort((a, b) => {
      const x = key(a), y = key(b);
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (x > y ? 1 : -1) * SORT.dir;
    });
    LAST_VIEW = view;

    $("#res-empty").classList.toggle("hidden", rows.length > 0);
    $("#res-table thead").innerHTML = rows.length
      ? "<tr>" + cols.map(([k, l, n]) => `<th data-k="${k}" class="${n ? "num" : ""} ${SORT.k === k ? "sorted" : ""}">${l}${SORT.k === k ? (SORT.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>"
      : "";
    $$("#res-table th").forEach((th) => (th.onclick = () => {
      SORT = { k: th.dataset.k, dir: SORT.k === th.dataset.k ? -SORT.dir : (["name", "formula", "rank"].includes(th.dataset.k) ? 1 : -1) };
      renderResults();
    }));

    $("#res-table tbody").innerHTML = view.map((r) => {
      const s = scoreOf(r);
      const cells = cols.map(([k, , n]) => {
        if (k === "score") return `<td>${s === null ? '<span class="faint">–</span>' : `<div class="scorebar"><div class="bar ${s > 66 ? "green" : ""}"><i style="width:${s}%"></i></div><b>${s}</b></div>`}</td>`;
        if (k === "e_class") return `<td>${r.status === "error" ? '<span class="pill error">error</span>' : `<span class="pill ${(r.e_class || "").toLowerCase()}">${esc(r.e_class)}</span>${r.e_class_note ? ' <span class="faint" title="uncertain">?</span>' : ""}`}</td>`;
        if (k === "name") return `<td class="nm" title="${esc(r.name)}">${esc(r.name)}</td>`;
        if (k === "formula") return `<td class="mono">${esc(r.reduced_formula || r.formula || "")}</td>`;
        if (k === "warnings") {
          const w = (r.warnings || []).length + (r.status === "error" ? 1 : 0);
          return `<td title="${esc((r.warnings || []).join("\n") || r.error || "")}">${w ? `<span class="warn-ic">⚠ ${w}</span>` : ""}</td>`;
        }
        if (k === "gap_eV" && r.gap_eV !== undefined) return `<td class="num">${fmtNum(r.gap_eV, 2)}<span class="faint"> ±${fmtNum(r.gap_std_eV, 1)}</span></td>`;
        if (typeof r[k] === "boolean") return `<td>${r[k] ? "✓" : "–"}</td>`;
        return `<td class="${n ? "num" : ""}">${esc(fmtNum(r[k], k === "p_metal" ? 2 : 3))}</td>`;
      }).join("");
      return `<tr data-i="${rows.indexOf(r)}" class="${SEL === r ? "sel" : ""}">${cells}</tr>`;
    }).join("");

    $$("#res-table tbody tr").forEach((tr) => (tr.onclick = () => store.emit("drawer:open", rows[+tr.dataset.i])));
    if (SUBTAB === "charts") renderCharts(view);
  }

  async function loadRun(dir, jump) {
    try {
      const j = await api("/api/load_run", { path: dir });
      store.RES = { rows: j.results || [], cfg: j.config, runDir: dir, status: j.status, live: false };
      SORT = { k: "score", dir: -1 };
      renderResults();
      if (jump) store.emit("nav:go", "results");
    } catch (e) {
      toast("Could not open run", e.message + " (is results.json there?)", "error", 8000);
    }
  }

  store.on("results:update", renderResults);
  store.on("drawer:select", (r) => {
    SEL = r;
    renderResults();
  });
  store.on("run:load", ({ path, jump }) => {
    if (path) loadRun(path, !!jump);
  });

  window.addEventListener("resize", () => {
    if (SUBTAB !== "charts") return;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => renderCharts(LAST_VIEW), 120);
  });

  registerView({
    id: "results",
    label: "Results",
    icon: "table",
    group: "WORKSPACE",
    render() {
      ensureChartsUI();
      $("#res-q").oninput = renderResults;
      $("#res-app").onchange = renderResults;
      $("#res-csv").onclick = () => api("/api/open", { path: store.RES.runDir + "\\results.csv" }).catch((e) => toast("Cannot open", e.message, "error"));
      $("#res-report").onclick = () => api("/api/open", { path: store.RES.runDir + "\\report.html" }).catch((e) => toast("Cannot open", e.message, "error"));
      $("#res-dir").onclick = () => api("/api/open", { path: store.RES.runDir }).catch((e) => toast("Cannot open", e.message, "error"));
      $("#res-load").onclick = async () => {
        const r = await api("/api/pick", { kind: "folder", start: store.META.settings.output_dir });
        if (r.path) loadRun(r.path, true);
      };
      renderResults();
    },
  });
})();
