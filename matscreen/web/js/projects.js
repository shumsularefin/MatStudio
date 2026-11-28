/* MatScreen Studio — Projects, tags, notes, favourites & side-by-side compare */
"use strict";

(() => {
  const { $, $$, esc, fmtNum, api, toast, registerView } = window.Core;
  const store = window.Store;

  const LS_KEY = "matscreen.projects.v1";
  const COMPARE_PROPS = [
    ["formula", "Formula", ""],
    ["e_class", "Class", ""],
    ["gap_eV", "Band gap", "eV"],
    ["gap_std_eV", "Gap uncertainty", "eV"],
    ["p_metal", "P(metal)", ""],
    ["family_label", "Crystal family", ""],
    ["spacegroup", "Space group", ""],
    ["a", "Lattice a", "Å"],
    ["b", "Lattice b", "Å"],
    ["c", "Lattice c", "Å"],
    ["density", "Density", "g/cm³"],
    ["B_GPa", "Bulk modulus B", "GPa"],
    ["Ef_eV_atom", "Formation energy Ef", "eV/atom"],
    ["E_hull_eV_atom", "Energy above hull", "eV/atom"],
    ["stability_score", "Stability", ""],
    ["SQ_efficiency_pct", "SQ limit", "%"],
    ["tolerance_t", "Tolerance factor t", ""],
    ["CBM_vac_eV", "CBM (vac)", "eV"],
    ["VBM_vac_eV", "VBM (vac)", "eV"],
    ["confidence", "Confidence", ""],
    ["time_s", "Time", "s"],
  ];

  let STATE = loadLocal();
  let ACTIVE_PROJECT = null;
  let FILTER_MODE = "all"; // "all" | "fav" | "tag:<tag>"
  let SEARCH_Q = "";
  let COMPARE_KEYS = [];
  let RUN_LIST = [];
  let RUN_DIFF = null;

  function emptyState() {
    return { version: 1, projects: {}, materials: {} };
  }

  function loadLocal() {
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (!raw) return emptyState();
      const parsed = JSON.parse(raw);
      return {
        version: 1,
        projects: parsed.projects || {},
        materials: parsed.materials || {},
      };
    } catch (e) {
      return emptyState();
    }
  }

  function saveLocal() {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify(STATE));
    } catch (e) { /* quota / private mode */ }
  }

  async function syncFromServer() {
    try {
      const remote = await api("/api/projects");
      if (remote && typeof remote === "object" && remote.projects && remote.materials) {
        STATE = {
          version: 1,
          projects: { ...STATE.projects, ...remote.projects },
          materials: { ...STATE.materials, ...remote.materials },
        };
        saveLocal();
      }
    } catch (e) {
      /* /api/projects not wired yet — local-storage fallback is active */
    }
  }

  function persist(actionPayload) {
    saveLocal();
    api("/api/projects", actionPayload || { state: STATE }).catch(() => {
      /* graceful fallback when backend route is not yet wired */
    });
  }

  function matKey(row) {
    return String(row?.name || row?.formula || "").trim();
  }

  function ensureMat(key) {
    if (!STATE.materials[key]) {
      STATE.materials[key] = { tags: [], note: "", favourite: false, updated_at: Date.now() / 1000 };
    }
    return STATE.materials[key];
  }

  function pruneMat(key) {
    const m = STATE.materials[key];
    if (m && !m.tags?.length && !m.note && !m.favourite) {
      delete STATE.materials[key];
    }
  }

  function currentRowsByKey() {
    const map = new Map();
    (store.RES?.rows || []).forEach((r) => {
      const k = matKey(r);
      if (k) map.set(k, r);
    });
    return map;
  }

  function allKnownMaterials() {
    const map = currentRowsByKey();
    Object.keys(STATE.materials).forEach((k) => {
      if (!map.has(k)) map.set(k, { name: k, formula: "", _savedOnly: true });
    });
    return [...map.entries()].map(([key, row]) => ({ key, row, meta: STATE.materials[key] || { tags: [], note: "", favourite: false } }));
  }

  function allTags() {
    const set = new Set();
    Object.values(STATE.materials).forEach((m) => (m.tags || []).forEach((t) => set.add(t)));
    return [...set].sort();
  }

  function projectsForMaterial(key) {
    return Object.values(STATE.projects).filter((p) => (p.materials || []).includes(key));
  }

  // ------------------------------------------------------------------ Mutations
  function createProject(name, desc) {
    const clean = (name || "").trim();
    if (!clean) {
      toast("Project name required", "Enter a short folder name.", "warn");
      return;
    }
    const id = clean.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 28) + "-" + Math.random().toString(36).slice(2, 6);
    const now = Date.now() / 1000;
    STATE.projects[id] = { id, name: clean, description: (desc || "").trim(), runs: [], materials: [], created_at: now, updated_at: now };
    ACTIVE_PROJECT = id;
    persist({ action: "create_project", project: STATE.projects[id], state: STATE });
    render();
  }

  function deleteProject(id) {
    if (!STATE.projects[id]) return;
    delete STATE.projects[id];
    if (ACTIVE_PROJECT === id) ACTIVE_PROJECT = null;
    persist({ action: "delete_project", project_id: id, state: STATE });
    render();
  }

  function attachCurrentRun(projectId) {
    const p = STATE.projects[projectId];
    const runDir = store.RES?.runDir;
    if (!p || !runDir) return;
    p.runs = p.runs || [];
    if (!p.runs.some((r) => r.path === runDir)) {
      p.runs.push({ path: runDir, label: runDir.split(/[/\\]/).pop() || runDir, added_at: Date.now() / 1000 });
      p.updated_at = Date.now() / 1000;
      persist({ action: "add_run", project_id: projectId, run_path: runDir, state: STATE });
      toast("Run attached", p.name, "ok");
      render();
    }
  }

  function toggleMaterialInProject(projectId, key) {
    const p = STATE.projects[projectId];
    if (!p) return;
    p.materials = p.materials || [];
    const idx = p.materials.indexOf(key);
    if (idx >= 0) p.materials.splice(idx, 1);
    else p.materials.push(key);
    p.updated_at = Date.now() / 1000;
    persist({ action: "toggle_project_material", project_id: projectId, material_key: key, state: STATE });
    render();
  }

  function toggleFavourite(key) {
    const m = ensureMat(key);
    m.favourite = !m.favourite;
    m.updated_at = Date.now() / 1000;
    pruneMat(key);
    persist({ action: "set_favourite", material_key: key, favourite: m.favourite, state: STATE });
    render();
  }

  function addTag(key, tag) {
    const clean = (tag || "").trim();
    if (!clean) return;
    const m = ensureMat(key);
    if (!m.tags.includes(clean)) m.tags.push(clean);
    m.updated_at = Date.now() / 1000;
    persist({ action: "add_tag", material_key: key, tag: clean, state: STATE });
    render();
  }

  function removeTag(key, tag) {
    const m = STATE.materials[key];
    if (!m) return;
    m.tags = (m.tags || []).filter((t) => t !== tag);
    m.updated_at = Date.now() / 1000;
    pruneMat(key);
    persist({ action: "remove_tag", material_key: key, tag, state: STATE });
    render();
  }

  function setNote(key, note) {
    const clean = (note || "").trim();
    if (!clean && !STATE.materials[key]) return;
    const m = ensureMat(key);
    m.note = clean;
    m.updated_at = Date.now() / 1000;
    pruneMat(key);
    persist({ action: "set_note", material_key: key, note: clean, state: STATE });
  }

  function toggleCompare(key) {
    const idx = COMPARE_KEYS.indexOf(key);
    if (idx >= 0) {
      COMPARE_KEYS.splice(idx, 1);
    } else {
      if (COMPARE_KEYS.length >= 4) {
        toast("Compare limit reached", "Select up to 4 materials for side-by-side comparison.", "warn");
        return;
      }
      COMPARE_KEYS.push(key);
    }
    render();
  }

  // ------------------------------------------------------------------ Run comparison
  async function loadRunsForCompare() {
    RUN_LIST = await api("/api/runs").catch(() => []);
  }

  async function runCompareRuns(pathA, pathB) {
    if (!pathA || !pathB || pathA === pathB) {
      toast("Pick two different runs", "Select Run A and Run B to compare.", "warn");
      return;
    }
    try {
      const [a, b] = await Promise.all([
        api(`/api/run?path=${encodeURIComponent(pathA)}`),
        api(`/api/run?path=${encodeURIComponent(pathB)}`),
      ]);
      const rowsA = a.rows || [];
      const rowsB = b.rows || [];
      const mapA = new Map(rowsA.map((r) => [matKey(r), r]));
      const mapB = new Map(rowsB.map((r) => [matKey(r), r]));
      const common = [...mapA.keys()].filter((k) => mapB.has(k)).sort();
      const onlyA = [...mapA.keys()].filter((k) => !mapB.has(k)).sort();
      const onlyB = [...mapB.keys()].filter((k) => !mapA.has(k)).sort();
      RUN_DIFF = {
        pathA,
        pathB,
        onlyA,
        onlyB,
        rows: common.map((k) => {
          const ra = mapA.get(k);
          const rb = mapB.get(k);
          const numDelta = (f) => (typeof ra[f] === "number" && typeof rb[f] === "number") ? rb[f] - ra[f] : null;
          return {
            key: k,
            formula: rb.reduced_formula || rb.formula || ra.formula || "",
            classA: ra.e_class || "–",
            classB: rb.e_class || "–",
            dGap: numDelta("gap_eV"),
            dB: numDelta("B_GPa"),
            dEf: numDelta("Ef_eV_atom"),
            dEhull: numDelta("E_hull_eV_atom"),
          };
        }),
      };
      render();
    } catch (e) {
      toast("Could not load runs", e.message || "Run data unavailable.", "error");
    }
  }

  // ------------------------------------------------------------------ Renderers
  function renderCompareSection(rowsMap) {
    const selected = COMPARE_KEYS.map((k) => ({ key: k, row: rowsMap.get(k) || { name: k } }));
    if (selected.length < 2) {
      return `<div class="card" style="margin-top:14px">
        <div class="card-h"><h2>Side-by-side comparison (2–4 materials)</h2><span class="hint">${selected.length}/4 selected</span></div>
        <div class="card-b"><p class="hint">Tick <b>Compare</b> on 2 to 4 materials above to inspect their properties side by side.</p></div>
      </div>`;
    }

    const propRows = COMPARE_PROPS.map(([k, label, unit]) => {
      const vals = selected.map((s) => s.row[k]);
      if (vals.every((v) => v === undefined || v === null || v === "")) return "";
      const nums = vals.filter((v) => typeof v === "number" && !Number.isNaN(v));
      const minV = nums.length >= 2 ? Math.min(...nums) : null;
      const maxV = nums.length >= 2 ? Math.max(...nums) : null;
      const cells = vals.map((v) => {
        if (v === undefined || v === null || v === "") return `<td class="faint">–</td>`;
        if (typeof v === "number") {
          const mark = minV !== null && maxV !== null && minV !== maxV
            ? (v === maxV ? ' style="font-weight:600;color:var(--green)"' : v === minV ? ' style="color:var(--amber)"' : "")
            : "";
          return `<td class="num"${mark}>${esc(fmtNum(v, k === "p_metal" ? 2 : 3))}</td>`;
        }
        return `<td>${esc(v)}</td>`;
      }).join("");
      return `<tr><td><b>${esc(label)}</b>${unit ? ` <span class="faint">(${esc(unit)})</span>` : ""}</td>${cells}</tr>`;
    }).join("");

    return `<div class="card" style="margin-top:14px">
      <div class="card-h">
        <h2>Side-by-side comparison (${selected.length} materials)</h2>
        <button class="btn sm" id="proj-cmp-clear">Clear selection</button>
      </div>
      <div class="card-b scroll-x">
        <table class="tbl">
          <thead><tr><th>Property</th>${selected.map((s) => `<th>${esc(s.key)}</th>`).join("")}</tr></thead>
          <tbody>${propRows}</tbody>
        </table>
      </div>
    </div>`;
  }

  function renderRunCompareSection() {
    if (!RUN_LIST.length) return "";
    const opts = RUN_LIST.map((r) => `<option value="${esc(r.path)}">${esc(r.name)} (${r.n ?? "?"})</option>`).join("");
    const diffHtml = RUN_DIFF ? `
      <div class="hint" style="margin:8px 0">
        Common: <b>${RUN_DIFF.rows.length}</b> · Only in A: <b>${RUN_DIFF.onlyA.length}</b> · Only in B: <b>${RUN_DIFF.onlyB.length}</b>
      </div>
      ${RUN_DIFF.rows.length ? `<div class="scroll-x"><table class="tbl">
        <thead><tr><th>Material</th><th>Formula</th><th>Class A → B</th><th class="num">Δ Gap (eV)</th><th class="num">Δ B (GPa)</th><th class="num">Δ Ef (eV/at)</th><th class="num">Δ E_hull</th></tr></thead>
        <tbody>${RUN_DIFF.rows.map((d) => `<tr>
          <td><b>${esc(d.key)}</b></td>
          <td class="mono">${esc(d.formula)}</td>
          <td>${esc(d.classA)} → ${esc(d.classB)}</td>
          <td class="num">${d.dGap === null ? "–" : esc(fmtNum(d.dGap, 3))}</td>
          <td class="num">${d.dB === null ? "–" : esc(fmtNum(d.dB, 2))}</td>
          <td class="num">${d.dEf === null ? "–" : esc(fmtNum(d.dEf, 3))}</td>
          <td class="num">${d.dEhull === null ? "–" : esc(fmtNum(d.dEhull, 3))}</td>
        </tr>`).join("")}</tbody>
      </table></div>` : ""}` : "";

    return `<div class="card" style="margin-top:14px">
      <div class="card-h"><h2>Compare screening runs</h2></div>
      <div class="card-b">
        <div class="row" style="gap:8px;flex-wrap:wrap">
          <select class="input" id="proj-run-a" style="max-width:260px">${opts}</select>
          <span class="hint">vs</span>
          <select class="input" id="proj-run-b" style="max-width:260px">${opts}</select>
          <button class="btn sm primary" id="proj-run-cmp">Compare runs</button>
        </div>
        ${diffHtml}
      </div>
    </div>`;
  }

  function render() {
    const root = $("#v-projects");
    if (!root) return;

    const projects = Object.values(STATE.projects).sort((a, b) => (b.updated_at || 0) - (a.updated_at || 0));
    const favCount = Object.values(STATE.materials).filter((m) => m.favourite).length;
    const rowsMap = currentRowsByKey();
    const allMats = allKnownMaterials();
    const tags = allTags();

    const filteredMats = allMats.filter(({ key, row, meta }) => {
      if (ACTIVE_PROJECT) {
        const p = STATE.projects[ACTIVE_PROJECT];
        if (p && !(p.materials || []).includes(key)) return false;
      }
      if (FILTER_MODE === "fav" && !meta.favourite) return false;
      if (FILTER_MODE.startsWith("tag:") && !(meta.tags || []).includes(FILTER_MODE.slice(4))) return false;
      if (SEARCH_Q) {
        const hay = [key, row.formula, row.reduced_formula, ...(meta.tags || []), meta.note || ""].join(" ").toLowerCase();
        if (!hay.includes(SEARCH_Q)) return false;
      }
      return true;
    });

    const activeProj = ACTIVE_PROJECT ? STATE.projects[ACTIVE_PROJECT] : null;

    root.innerHTML = `
      <div class="page-h">
        <div>
          <h1>Projects & Compare</h1>
          <div class="hint">${projects.length} projects · ${favCount} favourites · ${allMats.length} materials in workspace</div>
        </div>
      </div>

      <div class="grid2" style="gap:14px;align-items:start">
        <div class="card">
          <div class="card-h"><h2>Project folders</h2></div>
          <div class="card-b">
            <div class="row" style="gap:6px;margin-bottom:10px">
              <input class="input" id="proj-new-name" placeholder="New project name (e.g. Solar Oxides)" style="flex:1">
              <button class="btn sm primary" id="proj-create">Create</button>
            </div>
            ${projects.length ? projects.map((p) => `
              <div class="li ${ACTIVE_PROJECT === p.id ? "sel" : ""}" style="cursor:pointer" data-proj-sel="${esc(p.id)}">
                <div class="grow">
                  <b>${esc(p.name)}</b>
                  <div class="hint">${(p.materials || []).length} materials · ${(p.runs || []).length} runs</div>
                </div>
                <button class="btn sm" data-proj-del="${esc(p.id)}" title="Delete project">×</button>
              </div>`).join("") : `<div class="hint">No projects yet. Create one to group runs and candidates.</div>`}
            ${activeProj && store.RES?.runDir ? `
              <div class="row" style="margin-top:10px;gap:8px">
                <button class="btn sm" id="proj-attach-run">Attach current run to "${esc(activeProj.name)}"</button>
                <button class="btn sm" id="proj-show-all">Show all materials</button>
              </div>` : activeProj ? `<div style="margin-top:10px"><button class="btn sm" id="proj-show-all">Show all materials</button></div>` : ""}
          </div>
        </div>

        <div class="card">
          <div class="card-h"><h2>Filters & Tags</h2></div>
          <div class="card-b">
            <input class="input" id="proj-search" placeholder="Search material, formula, tag, or note..." value="${esc(SEARCH_Q)}" style="margin-bottom:10px">
            <div class="row" style="gap:6px;flex-wrap:wrap">
              <span class="chip ${FILTER_MODE === "all" ? "on" : ""}" data-pf="all">All</span>
              <span class="chip ${FILTER_MODE === "fav" ? "on" : ""}" data-pf="fav">★ Favourites</span>
              ${tags.map((t) => `<span class="chip ${FILTER_MODE === "tag:" + t ? "on" : ""}" data-pf="tag:${esc(t)}">#${esc(t)}</span>`).join("")}
            </div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-top:14px">
        <div class="card-h">
          <h2>Materials ${activeProj ? `in ${esc(activeProj.name)}` : ""} (${filteredMats.length})</h2>
          <span class="hint">Select 2–4 materials to compare side by side</span>
        </div>
        <div class="card-b scroll-x">
          ${filteredMats.length ? `<table class="tbl">
            <thead><tr><th>Compare</th><th>★</th><th>Material</th><th>Formula</th><th>Gap (eV)</th><th>Tags</th><th>Note</th>${activeProj ? "<th>Folder</th>" : ""}</tr></thead>
            <tbody>
              ${filteredMats.map(({ key, row, meta }) => `<tr>
                <td><input type="checkbox" data-cmp="${esc(key)}" ${COMPARE_KEYS.includes(key) ? "checked" : ""}></td>
                <td><button class="btn sm" data-fav="${esc(key)}" title="Toggle favourite">${meta.favourite ? "★" : "☆"}</button></td>
                <td><b>${esc(key)}</b></td>
                <td class="mono">${esc(row.reduced_formula || row.formula || "–")}</td>
                <td class="num">${row.gap_eV !== undefined ? esc(fmtNum(row.gap_eV, 2)) : "–"}</td>
                <td>
                  <div class="row" style="gap:4px;flex-wrap:wrap">
                    ${(meta.tags || []).map((t) => `<span class="chip on">${esc(t)} <b data-rm-tag="${esc(key)}:::${esc(t)}" style="cursor:pointer;margin-left:3px">×</b></span>`).join("")}
                    <input class="input" style="width:90px;padding:2px 6px;font-size:12px" placeholder="+ tag" data-add-tag="${esc(key)}">
                  </div>
                </td>
                <td><input class="input" style="min-width:160px;padding:3px 6px;font-size:12px" placeholder="Add note..." value="${esc(meta.note || "")}" data-note="${esc(key)}"></td>
                ${activeProj ? `<td><button class="btn sm" data-proj-mat="${esc(key)}">${(activeProj.materials || []).includes(key) ? "Remove" : "Add"}</button></td>` : ""}
              </tr>`).join("")}
            </tbody>
          </table>` : `<div class="empty"><div class="big">📁</div>No materials match this filter. Load a run in Results or clear filters.</div>`}
        </div>
      </div>

      ${renderCompareSection(rowsMap)}
      ${renderRunCompareSection()}
    `;

    bindEvents(root);
  }

  function bindEvents(root) {
    const createBtn = $("#proj-create", root);
    if (createBtn) {
      createBtn.onclick = () => createProject($("#proj-new-name", root)?.value);
    }
    const newInput = $("#proj-new-name", root);
    if (newInput) {
      newInput.onkeydown = (e) => { if (e.key === "Enter") createProject(newInput.value); };
    }
    $$("[data-proj-sel]", root).forEach((el) => {
      el.onclick = (e) => {
        if (e.target.closest("[data-proj-del]")) return;
        ACTIVE_PROJECT = ACTIVE_PROJECT === el.dataset.projSel ? null : el.dataset.projSel;
        render();
      };
    });
    $$("[data-proj-del]", root).forEach((btn) => {
      btn.onclick = (e) => { e.stopPropagation(); deleteProject(btn.dataset.projDel); };
    });
    const attachBtn = $("#proj-attach-run", root);
    if (attachBtn && ACTIVE_PROJECT) attachBtn.onclick = () => attachCurrentRun(ACTIVE_PROJECT);
    const showAllBtn = $("#proj-show-all", root);
    if (showAllBtn) showAllBtn.onclick = () => { ACTIVE_PROJECT = null; render(); };

    const searchEl = $("#proj-search", root);
    if (searchEl) {
      searchEl.oninput = () => { SEARCH_Q = searchEl.value.toLowerCase(); render(); };
    }
    $$("[data-pf]", root).forEach((ch) => {
      ch.onclick = () => { FILTER_MODE = ch.dataset.pf; render(); };
    });
    $$("[data-fav]", root).forEach((btn) => {
      btn.onclick = () => toggleFavourite(btn.dataset.fav);
    });
    $$("[data-cmp]", root).forEach((cb) => {
      cb.onchange = () => toggleCompare(cb.dataset.cmp);
    });
    $$("[data-rm-tag]", root).forEach((el) => {
      el.onclick = () => {
        const [k, t] = el.dataset.rmTag.split(":::");
        removeTag(k, t);
      };
    });
    $$("[data-add-tag]", root).forEach((inp) => {
      inp.onkeydown = (e) => {
        if (e.key === "Enter" && inp.value.trim()) {
          addTag(inp.dataset.addTag, inp.value);
        }
      };
    });
    $$("[data-note]", root).forEach((inp) => {
      inp.onchange = () => setNote(inp.dataset.note, inp.value);
    });
    $$("[data-proj-mat]", root).forEach((btn) => {
      btn.onclick = () => { if (ACTIVE_PROJECT) toggleMaterialInProject(ACTIVE_PROJECT, btn.dataset.projMat); };
    });

    const clearCmp = $("#proj-cmp-clear", root);
    if (clearCmp) clearCmp.onclick = () => { COMPARE_KEYS = []; render(); };

    const runCmpBtn = $("#proj-run-cmp", root);
    if (runCmpBtn) {
      runCmpBtn.onclick = () => runCompareRuns($("#proj-run-a", root)?.value, $("#proj-run-b", root)?.value);
    }
  }

  store.on("results:update", () => {
    if ($("#v-projects")?.classList.contains("active")) render();
  });

  registerView({
    id: "projects",
    label: "Projects & Compare",
    icon: "folder",
    group: "Workspace",
    render() {
      syncFromServer().then(render);
    },
    onActivate() {
      Promise.all([syncFromServer(), loadRunsForCompare()]).then(render);
    },
  });
})();
