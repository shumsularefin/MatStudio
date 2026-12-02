/* MatScreen Studio — Onboarding tour, "Explain this result" helper, and keyboard shortcut help */
"use strict";

(() => {
  const TOUR_KEY = "matscreen.onboarding.v1.done";
  let initialized = false;
  let tourStep = 0;
  let currentDrawerRow = null;

  const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));

  const TOUR_STEPS = [
    {
      title: "Welcome to MatScreen Studio",
      body: "Screen inorganic crystals offline using ML interatomic potentials and property models. Everything runs locally in five plain-language steps — no coding required.",
      selector: ".sidebar",
      view: "new",
    },
    {
      title: "1. Bring your crystal structures or formulas",
      body: "Load CIF/POSCAR/vasprun.xml files, paste a list of chemical formulas, or generate compositions from templates like ABO3 perovskites.",
      selector: "#v-new .card",
      view: "new",
    },
    {
      title: "2. Pick your application & hover ⓘ tooltips",
      body: "Choose a target (Solar, OER/HER, Battery, Thermoelectric, etc.). Every parameter has an ⓘ badge — hover or focus it with Tab to read what it means.",
      selector: "#apps",
      view: "new",
    },
    {
      title: "3. Start screening & watch Live Monitor",
      body: "Pick a calculation tier (Small is fast for quick checks; Medium/Heavy add more accuracy and properties), then click Start screening or press Ctrl + Enter.",
      selector: "#run-btn",
      view: "new",
    },
    {
      title: "4. Inspect & explain any result",
      body: "Open Results and click any material to view its details. Use \"Explain this result\" for a plain-language summary of score, E_hull, band gap, confidence, and warnings. Press ? anytime for shortcuts.",
      selector: '.nav[data-view="results"]',
      view: null,
    },
  ];

  function injectStyles() {
    if (document.getElementById("ms-onboarding-css")) return;
    const style = document.createElement("style");
    style.id = "ms-onboarding-css";
    style.textContent = `
      .ms-tour-backdrop {
        position: fixed; inset: 0; background: transparent;
        z-index: 79;
      }
      .ms-tour-spotlight-box {
        position: fixed; pointer-events: none; z-index: 80;
        border: 2px solid var(--accent);
        border-radius: 12px;
        box-shadow: 0 0 0 9999px rgba(0, 0, 0, 0.45), 0 0 0 4px var(--accent-soft);
        transition: top 0.2s ease, left 0.2s ease, width 0.2s ease, height 0.2s ease;
      }
      .ms-tour-card {
        position: fixed; z-index: 82;
        width: min(400px, 92vw); max-height: 82vh; overflow-y: auto;
        background: var(--card); color: var(--ink);
        border: 1px solid var(--line-2); border-radius: var(--r-lg, 16px);
        box-shadow: var(--shadow-lg); padding: 18px 20px;
        transition: top 0.2s ease, left 0.2s ease;
      }
      .ms-modal-backdrop {
        position: fixed; inset: 0; background: rgba(0, 0, 0, 0.36);
        backdrop-filter: blur(3px); z-index: 80;
        display: grid; place-items: center; padding: 16px;
      }
      .ms-modal-card {
        width: min(560px, 94vw); max-height: 86vh; overflow-y: auto;
        background: var(--card); color: var(--ink);
        border: 1px solid var(--line-2); border-radius: var(--r-lg, 16px);
        box-shadow: var(--shadow-lg); padding: 20px 22px;
      }
      .ms-modal-head {
        display: flex; align-items: center; justify-content: space-between; gap: 12px;
        margin-bottom: 10px;
      }
      .ms-modal-head h2 { margin: 0; font-size: 17px; }
      .ms-step-pill {
        font-size: 11px; font-weight: 700; padding: 2px 9px; border-radius: 99px;
        background: var(--accent-soft); color: var(--accent-2);
      }
      .ms-modal-foot {
        display: flex; align-items: center; justify-content: space-between; gap: 8px;
        margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--line);
        flex-wrap: wrap;
      }
      .ms-explain-box {
        margin: 10px 0 14px; padding: 12px 14px; border-radius: 12px;
        background: var(--card-2); border: 1px solid var(--line-2);
        font-size: 12.5px; line-height: 1.55;
      }
      .ms-explain-box h4 {
        margin: 0 0 8px; font-size: 13px; color: var(--accent-2);
      }
      .ms-explain-list {
        margin: 0; padding-left: 18px; display: grid; gap: 6px;
      }
      .ms-kbd-grid {
        display: grid; grid-template-columns: auto 1fr; gap: 10px 16px;
        align-items: center; margin-top: 10px; font-size: 13px;
      }
    `;
    document.head.appendChild(style);
  }

  // The "seen" flag is kept in settings.json on disk (the browser storage of the app window is not
  // reliable between launches), with localStorage only as a fallback.
  function serverSettings() {
    return (window.Store && window.Store.META && window.Store.META.settings) || {};
  }

  function isTourDone() {
    const s = serverSettings();
    if (s.ui && s.ui.tour_done) return true;
    try { return localStorage.getItem(TOUR_KEY) === "1"; } catch (e) { return false; }
  }

  function markTourDone() {
    try { localStorage.setItem(TOUR_KEY, "1"); } catch (e) { }
    const s = serverSettings();
    s.ui = Object.assign({}, s.ui, { tour_done: true });
    try {
      fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ui: { tour_done: true } }) }).catch(() => {});
    } catch (e) { }
  }

  function resetTour() {
    try { localStorage.removeItem(TOUR_KEY); } catch (e) { }
  }

  function clearSpotlight() {
    const sp = document.getElementById("ms-tour-spotlight-box");
    if (sp) sp.remove();
  }

  function closeTour(save = false) {
    clearSpotlight();
    window.removeEventListener("resize", positionTour);
    const el = document.getElementById("ms-tour-modal");
    if (el) el.remove();
    const card = document.getElementById("ms-tour-card");
    if (card) card.remove();
    if (save) markTourDone();
  }

  function positionTour() {
    const step = TOUR_STEPS[tourStep];
    const card = document.getElementById("ms-tour-card");
    if (!step || !card) return;
    const target = step.selector ? document.querySelector(step.selector) : null;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const cw = card.offsetWidth || 380;
    const ch = card.offsetHeight || 200;

    let sp = document.getElementById("ms-tour-spotlight-box");
    if (target) {
      const r = target.getBoundingClientRect();
      const pad = 6;
      if (!sp) {
        sp = document.createElement("div");
        sp.id = "ms-tour-spotlight-box";
        sp.className = "ms-tour-spotlight-box";
        document.body.appendChild(sp);
      }
      sp.style.top = `${Math.max(4, r.top - pad)}px`;
      sp.style.left = `${Math.max(4, r.left - pad)}px`;
      sp.style.width = `${Math.min(vw - 8, r.width + pad * 2)}px`;
      sp.style.height = `${Math.min(vh - 8, r.height + pad * 2)}px`;

      // Place card beside or below/above the target without covering it
      let top = r.bottom + 14;
      let left = Math.max(16, Math.min(vw - cw - 16, r.left));
      if (r.width < vw * 0.4 && r.right + cw + 24 < vw) {
        left = r.right + 16;
        top = Math.max(16, Math.min(vh - ch - 16, r.top));
      } else if (r.width < vw * 0.4 && r.left - cw - 24 > 0) {
        left = r.left - cw - 16;
        top = Math.max(16, Math.min(vh - ch - 16, r.top));
      } else if (top + ch > vh - 16) {
        top = Math.max(16, r.top - ch - 14);
      }
      card.style.top = `${Math.max(16, Math.min(vh - ch - 16, top))}px`;
      card.style.left = `${Math.max(16, Math.min(vw - cw - 16, left))}px`;
    } else {
      clearSpotlight();
      card.style.top = `${Math.max(16, (vh - ch) / 2)}px`;
      card.style.left = `${Math.max(16, (vw - cw) / 2)}px`;
    }
  }

  function renderTourStep() {
    const step = TOUR_STEPS[tourStep];
    if (!step) return closeTour(true);

    if (step.view && window.Core && typeof window.Core.go === "function") {
      window.Core.go(step.view);
    }

    const target = step.selector ? document.querySelector(step.selector) : null;
    if (target) {
      try { target.scrollIntoView({ block: "center", behavior: "instant" }); } catch (e) { }
    }

    let modal = document.getElementById("ms-tour-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "ms-tour-modal";
      modal.className = "ms-tour-backdrop";
      document.body.appendChild(modal);
    }

    let card = document.getElementById("ms-tour-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "ms-tour-card";
      card.className = "ms-tour-card";
      card.setAttribute("role", "dialog");
      card.setAttribute("aria-modal", "true");
      card.setAttribute("aria-labelledby", "ms-tour-title");
      document.body.appendChild(card);
    }

    const isFirst = tourStep === 0;
    const isLast = tourStep === TOUR_STEPS.length - 1;
    card.innerHTML = `
      <div class="ms-modal-head">
        <span class="ms-step-pill">Step ${tourStep + 1} of ${TOUR_STEPS.length}</span>
        <button type="button" class="btn ghost sm" id="ms-tour-skip" aria-label="Skip guided tour">Skip tour</button>
      </div>
      <h2 id="ms-tour-title">${esc(step.title)}</h2>
      <p style="margin:10px 0 0;color:var(--ink-2)">${esc(step.body)}</p>
      <div class="ms-modal-foot">
        <button type="button" class="btn" id="ms-tour-prev" ${isFirst ? "disabled" : ""}>Back</button>
        <div class="row">
          <button type="button" class="btn primary" id="ms-tour-next">${isLast ? "Finish" : "Next"}</button>
        </div>
      </div>
    `;

    card.querySelector("#ms-tour-skip").onclick = () => closeTour(true);
    card.querySelector("#ms-tour-prev").onclick = () => {
      if (tourStep > 0) { tourStep -= 1; renderTourStep(); }
    };
    card.querySelector("#ms-tour-next").onclick = () => {
      if (isLast) closeTour(true);
      else { tourStep += 1; renderTourStep(); }
    };
    modal.onclick = () => closeTour(true);

    window.removeEventListener("resize", positionTour);
    window.addEventListener("resize", positionTour);
    requestAnimationFrame(() => {
      positionTour();
      card.querySelector("#ms-tour-next")?.focus();
    });
  }

  function startTour(stepIndex = 0) {
    injectStyles();
    closeShortcuts();
    tourStep = Math.max(0, Math.min(TOUR_STEPS.length - 1, stepIndex));
    renderTourStep();
  }

  function closeShortcuts() {
    const el = document.getElementById("ms-shortcuts-modal");
    if (el) el.remove();
  }

  function openShortcuts() {
    injectStyles();
    if (document.getElementById("ms-shortcuts-modal")) return closeShortcuts();
    const modal = document.createElement("div");
    modal.id = "ms-shortcuts-modal";
    modal.className = "ms-modal-backdrop";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-labelledby", "ms-kbd-title");
    modal.innerHTML = `
      <div class="ms-modal-card">
        <div class="ms-modal-head">
          <h2 id="ms-kbd-title">Keyboard shortcuts &amp; help</h2>
          <button type="button" class="btn ghost sm" id="ms-kbd-close" aria-label="Close shortcuts dialog">✕</button>
        </div>
        <div class="ms-kbd-grid">
          <div><span class="kbd">?</span></div><div>Open or close this keyboard shortcuts dialog</div>
          <div><span class="kbd">Esc</span></div><div>Close the open drawer, tour, or dialog</div>
          <div><span class="kbd">Ctrl</span> + <span class="kbd">Enter</span></div><div>Start screening (on the New Screening view)</div>
          <div><span class="kbd">Tab</span> / <span class="kbd">Shift</span>+<span class="kbd">Tab</span></div><div>Move between buttons, inputs, and ⓘ parameter tooltips</div>
        </div>
        <div class="ms-modal-foot">
          <button type="button" class="btn" id="ms-kbd-tour">Restart guided tour</button>
          <button type="button" class="btn primary" id="ms-kbd-done">Close</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.querySelector("#ms-kbd-close").onclick = closeShortcuts;
    modal.querySelector("#ms-kbd-done").onclick = closeShortcuts;
    modal.querySelector("#ms-kbd-tour").onclick = () => { closeShortcuts(); startTour(0); };
    modal.onclick = (e) => { if (e.target === modal) closeShortcuts(); };
    modal.querySelector("#ms-kbd-done").focus();
  }

  function explainResult(row, appId) {
    if (!row) return { title: "No material selected", sections: [], html: "", text: "" };
    const store = window.Store || {};
    const META = store.META || {};
    const apps = store.RES?.cfg?.applications || [];
    const targetApp = appId || apps[0] || (row.scores ? Object.keys(row.scores)[0] : null);
    const appName = META.applications?.[targetApp]?.name || targetApp || "selected application";
    const sections = [];

    // 1. Score
    const sc = targetApp && row.scores ? row.scores[targetApp] : null;
    if (sc && typeof sc.score === "number") {
      const verdict = sc.score >= 75
        ? "strong candidate"
        : sc.score >= 50
          ? "promising, with some trade-offs"
          : "unlikely to be ideal for this target";
      const whyText = Array.isArray(sc.why) && sc.why.length ? ` Main factors: ${sc.why.join("; ")}.` : "";
      sections.push({
        label: "Application score",
        text: `${sc.score}/100 for ${appName} — ${verdict}.${whyText}`,
      });
    } else {
      sections.push({
        label: "Application score",
        text: "No application score was computed for this material.",
      });
    }

    // 2. Energy above hull (E_hull)
    const eHull = row.E_hull_eV_atom ?? row.e_hull_eV_atom;
    if (typeof eHull === "number" && Number.isFinite(eHull)) {
      const mev = Math.round(eHull * 1000);
      let stabMsg = "";
      if (eHull <= 0.025) {
        stabMsg = "on or very close to the convex hull — likely thermodynamically stable and synthesizable.";
      } else if (eHull <= 0.10) {
        stabMsg = "moderately above the hull (metastable) — may still form under careful synthesis conditions.";
      } else {
        stabMsg = "well above the hull — likely unstable and prone to decomposing into competing phases.";
      }
      const decomp = row.decomposes_to ? ` Competing phases: ${row.decomposes_to}.` : "";
      sections.push({
        label: "Phase stability (E_hull)",
        text: `${eHull.toFixed(3)} eV/atom (${mev} meV/atom) — ${stabMsg}${decomp}`,
      });
    } else if (typeof row.Ef_eV_atom === "number") {
      sections.push({
        label: "Formation energy",
        text: `Ef = ${row.Ef_eV_atom.toFixed(3)} eV/atom (E_hull was not computed in this tier).`,
      });
    } else {
      sections.push({
        label: "Phase stability (E_hull)",
        text: "Not computed in this run (enable the hull/phase-stability plugin or a higher tier to check competing phases).",
      });
    }

    // 3. Band gap & electronic class
    if (row.gap_eV !== undefined && row.gap_eV !== null) {
      const gap = Number(row.gap_eV);
      const std = row.gap_std_eV !== undefined ? ` ± ${Number(row.gap_std_eV).toFixed(2)}` : "";
      const eClass = row.e_class || (gap < 0.05 ? "Metal" : gap <= 3.5 ? "Semiconductor" : "Insulator");
      let gapNote = "";
      if (eClass === "Metal" || gap < 0.05) {
        gapNote = "behaves like a metal (no band gap; conducts electricity readily).";
      } else if (gap <= 3.5) {
        gapNote = "semiconductor range — can absorb visible/near-UV light depending on the exact gap.";
      } else {
        gapNote = "wide-gap insulator — transparent to visible light and electrically insulating.";
      }
      sections.push({
        label: "Band gap",
        text: `${eClass}, ${gap.toFixed(2)}${std} eV — ${gapNote} Note: ML/DFT gaps carry uncertainty and should be checked before final device design.`,
      });
    }

    // 4. Confidence
    const conf = row.confidence ?? row.class_confidence;
    if (typeof conf === "number" && Number.isFinite(conf)) {
      const pct = Math.round(conf * 100);
      const confNote = conf >= 0.8
        ? "high confidence (well within the training domain)."
        : conf >= 0.5
          ? "moderate confidence — treat borderline values with caution."
          : "low confidence (out-of-distribution or model disagreement) — verify with DFT/VASP before trusting.";
      sections.push({
        label: "Confidence",
        text: `${pct}% — ${confNote}`,
      });
    }

    // 5. Warnings
    const warns = Array.isArray(row.warnings) ? row.warnings.filter(Boolean) : [];
    if (warns.length) {
      sections.push({
        label: "Warnings",
        text: `${warns.length} warning(s) flagged: ${warns.join(" · ")}. Review these before exporting to DFT or experiment.`,
      });
    } else {
      sections.push({
        label: "Warnings",
        text: "No warnings were raised for this structure.",
      });
    }

    const title = `Plain-language summary: ${row.name || row.formula || "Material"}`;
    const html = `
      <div class="ms-explain-box" role="region" aria-label="Plain-language result explanation">
        <h4>${esc(title)}</h4>
        <ul class="ms-explain-list">
          ${sections.map((s) => `<li><b>${esc(s.label)}:</b> ${esc(s.text)}</li>`).join("")}
        </ul>
      </div>
    `;
    const text = `${title}\n` + sections.map((s) => `- ${s.label}: ${s.text}`).join("\n");
    return { title, sections, html, text };
  }

  function closeExplainModal() {
    const el = document.getElementById("ms-explain-modal");
    if (el) el.remove();
  }

  function openExplainModal(row, appId) {
    injectStyles();
    closeExplainModal();
    const exp = explainResult(row, appId);
    const modal = document.createElement("div");
    modal.id = "ms-explain-modal";
    modal.className = "ms-modal-backdrop";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-labelledby", "ms-exp-title");
    modal.innerHTML = `
      <div class="ms-modal-card">
        <div class="ms-modal-head">
          <h2 id="ms-exp-title">${esc(exp.title)}</h2>
          <button type="button" class="btn ghost sm" id="ms-exp-close" aria-label="Close explanation">✕</button>
        </div>
        ${exp.html}
        <div class="ms-modal-foot">
          <span class="hint">ML predictions are screening estimates, not DFT-exact.</span>
          <button type="button" class="btn primary" id="ms-exp-done">Got it</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.querySelector("#ms-exp-close").onclick = closeExplainModal;
    modal.querySelector("#ms-exp-done").onclick = closeExplainModal;
    modal.onclick = (e) => { if (e.target === modal) closeExplainModal(); };
    modal.querySelector("#ms-exp-done").focus();
  }

  function attachDrawerExplain(row) {
    currentDrawerRow = row;
    if (!row) return;
    const body = document.getElementById("dr-body");
    if (!body || document.getElementById("ms-explain-btn")) return;

    const bar = document.createElement("div");
    bar.className = "row";
    bar.style.marginBottom = "10px";
    bar.innerHTML = `<button type="button" class="btn sm" id="ms-explain-btn">Explain this result</button>`;
    const slot = document.createElement("div");
    slot.id = "ms-explain-slot";
    body.prepend(slot);
    body.prepend(bar);

    const btn = document.getElementById("ms-explain-btn");
    btn.onclick = () => {
      if (slot.innerHTML) {
        slot.innerHTML = "";
        btn.textContent = "Explain this result";
      } else {
        slot.innerHTML = explainResult(currentDrawerRow).html;
        btn.textContent = "Hide explanation";
      }
    };
  }

  function addHelpButton() {
    const tbRight = document.querySelector(".tb-right");
    if (!tbRight || document.getElementById("ms-help-btn")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn ghost icon-btn";
    btn.id = "ms-help-btn";
    btn.title = "Keyboard shortcuts & guided tour (?)";
    btn.setAttribute("aria-label", "Keyboard shortcuts and guided tour");
    btn.textContent = "?";
    btn.style.fontWeight = "700";
    const themeBtn = document.getElementById("theme-btn");
    if (themeBtn) tbRight.insertBefore(btn, themeBtn);
    else tbRight.appendChild(btn);
    btn.onclick = openShortcuts;
  }

  function init(store) {
    if (initialized) return;
    initialized = true;
    injectStyles();
    addHelpButton();

    const s = store || window.Store;
    if (s && typeof s.on === "function") {
      s.on("drawer:open", (row) => setTimeout(() => attachDrawerExplain(row), 0));
      s.on("ui:escape", () => {
        closeTour(false);
        closeShortcuts();
        closeExplainModal();
      });
    }

    document.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : "";
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target && e.target.isContentEditable);
      if (!typing && e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        openShortcuts();
      } else if (e.key === "Escape") {
        closeTour(false);
        closeShortcuts();
        closeExplainModal();
      }
    });

    // Show the tour once, only to brand-new users. Anyone who has already run a screening skips it;
    // it can always be reopened from the ? button or by pressing "?".
    const st = serverSettings();
    const experienced = Array.isArray(st.recent_runs) && st.recent_runs.length > 0;
    if (!isTourDone()) {
      if (experienced) markTourDone();
      else setTimeout(() => startTour(0), 250);
    }
  }

  window.MatOnboarding = {
    init,
    startTour,
    closeTour,
    resetTour,
    isTourDone,
    openShortcuts,
    closeShortcuts,
    explainResult,
    openExplainModal,
  };
})();
