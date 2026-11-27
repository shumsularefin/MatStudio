/* MatScreen Studio — Results table view */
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

  let SORT = { k: "score", dir: -1 };
  let FILTER = "all";
  let SEL = null;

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

  function renderResults() {
    const META = store.META;
    const RES = store.RES;
    if (!META || !$("#res-table")) return;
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

  registerView({
    id: "results",
    label: "Results",
    icon: "table",
    group: "WORKSPACE",
    render() {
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
