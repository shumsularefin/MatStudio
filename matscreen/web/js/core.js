/* MatScreen Studio — core shell, view registry, polling & shared helpers */
"use strict";

(() => {
  const store = window.Store;
  const views = new Map();

  // ------------------------------------------------------------------ DOM & format helpers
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
      const d = ICONS[s.dataset.i];
      if (!d) return;
      s.setAttribute("viewBox", "0 0 24 24");
      s.setAttribute("fill", s.dataset.i === "play" ? "currentColor" : "none");
      s.setAttribute("stroke", "currentColor");
      s.setAttribute("stroke-width", "1.8");
      s.setAttribute("stroke-linecap", "round");
      s.setAttribute("stroke-linejoin", "round");
      s.innerHTML = `<path d="${d}"/>`;
    });
  }

  function kv(pairs) {
    return `<dl class="kv">${pairs.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>`;
  }

  function css(v) {
    return getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  }

  function prepCanvas(cv) {
    const r = window.devicePixelRatio || 1;
    const w = cv.clientWidth;
    const h = +cv.getAttribute("height");
    if (cv.width !== w * r) {
      cv.width = w * r;
      cv.height = h * r;
      cv.style.height = h + "px";
    }
    const g = cv.getContext("2d");
    g.setTransform(r, 0, 0, r, 0, 0);
    g.clearRect(0, 0, w, h);
    return [g, w, h];
  }

  function paramTip(p) {
    if (!p) return "";
    return p.help || p.desc || p.description || p.tooltip || `${p.label || ""}${p.unit ? ` (${p.unit})` : ""}`.trim();
  }

  function sliderHTML(id, p, val) {
    const v = val ?? p.default;
    const tip = paramTip(p);
    const info = tip ? ` <span class="faint info-tip" title="${esc(tip)}" aria-label="${esc(tip)}" tabindex="0" role="note" style="cursor:help">ⓘ</span>` : "";
    if (p.options && Array.isArray(p.options)) {
      const opts = p.options.map((o) => {
        const ov = typeof o === "object" ? o.value : o;
        const ol = typeof o === "object" ? o.label : o;
        return `<option value="${esc(ov)}" ${String(ov) === String(v) ? "selected" : ""}>${esc(ol)}</option>`;
      }).join("");
      return `<div class="field"><label title="${esc(tip)}">${esc(p.label)}${info}</label><select class="input" id="${id}" data-sl>${opts}</select></div>`;
    }
    if (p.type === "bool" || (p.min === 0 && p.max === 1 && p.step === 1)) {
      return `<label class="switch" style="align-self:end" title="${esc(tip)}"><input type="checkbox" id="${id}" data-sl ${v ? "checked" : ""}><i></i>${esc(p.label)}${info}</label>`;
    }
    if (p.type === "text" || p.type === "string" || (p.min === undefined && p.max === undefined)) {
      const isNum = typeof v === "number" || p.type === "number" || p.type === "int" || p.type === "float";
      return `<div class="field"><label title="${esc(tip)}">${esc(p.label)} ${p.unit ? `<span class="faint">(${esc(p.unit)})</span>` : ""}${info}</label><input class="input" ${isNum ? `type="number" step="${p.step ?? "any"}"` : ""} id="${id}" data-sl value="${esc(v ?? "")}"></div>`;
    }
    return `<div class="field"><label title="${esc(tip)}">${esc(p.label)} ${p.unit ? `<span class="faint">(${esc(p.unit)})</span>` : ""}${info}</label>
      <div class="slider"><input type="range" id="${id}" data-sl min="${p.min}" max="${p.max}" step="${p.step}" value="${v}"><input class="input" data-num="${id}" value="${v}"></div></div>`;
  }

  function bindSliders(root, cb) {
    $$(`${root} [data-sl]`).forEach((s) => {
      const num = $(`${root} [data-num="${s.id}"]`);
      if (s.type === "checkbox") {
        s.onchange = () => cb(s.id, s.checked ? 1 : 0);
        return;
      }
      if (s.tagName === "SELECT") {
        s.onchange = () => cb(s.id, s.value);
        return;
      }
      if (!num) {
        s.oninput = () => cb(s.id, s.type === "number" ? +s.value : s.value);
        return;
      }
      s.oninput = () => { num.value = s.value; cb(s.id, +s.value); };
      num.onchange = () => { s.value = num.value; cb(s.id, +num.value); };
    });
  }

  // ------------------------------------------------------------------ view registry & navigation
  function ensureViewDOM(v) {
    let root = $("#v-" + v.id);
    if (!root) {
      root = document.createElement("section");
      root.className = "view";
      root.id = "v-" + v.id;
      $("#content").appendChild(root);
    }
    if (!$(`.nav[data-view="${v.id}"]`)) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "nav";
      btn.dataset.view = v.id;
      btn.setAttribute("aria-label", v.label || v.id);
      btn.innerHTML = `<svg data-i="${esc(v.icon || "cube")}" aria-hidden="true"></svg>${esc(v.label || v.id)}`;
      const foot = $(".side-foot");
      $(".sidebar").insertBefore(btn, foot);
      paintIcons(btn);
    }
    return root;
  }

  function enhanceA11y() {
    if (!$("#ms-a11y-css")) {
      const st = document.createElement("style");
      st.id = "ms-a11y-css";
      st.textContent = `.nav:focus-visible,.btn:focus-visible,.info-tip:focus-visible,.tile:focus-visible,.chip:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:6px;}`;
      document.head.appendChild(st);
    }
    const sb = $(".sidebar");
    if (sb) {
      if (!sb.getAttribute("role")) sb.setAttribute("role", "navigation");
      if (!sb.getAttribute("aria-label")) sb.setAttribute("aria-label", "Primary navigation");
    }
    $$(".nav").forEach((n) => {
      if (!n.getAttribute("type")) n.type = "button";
      const label = n.dataset.label || n.textContent.replace(/\s+/g, " ").trim();
      if (!n.getAttribute("aria-label") && label) n.setAttribute("aria-label", label);
      if (n.classList.contains("active")) n.setAttribute("aria-current", "page");
      else n.removeAttribute("aria-current");
    });
  }

  function registerView(spec) {
    if (!spec || !spec.id) throw new Error("registerView requires { id }");
    views.set(spec.id, spec);
  }

  function go(viewId) {
    $$(".nav").forEach((n) => {
      const active = n.dataset.view === viewId;
      n.classList.toggle("active", active);
      if (active) n.setAttribute("aria-current", "page");
      else n.removeAttribute("aria-current");
    });
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === "v-" + viewId));
    const content = $("#content");
    if (content) content.scrollTop = 0;
    const spec = views.get(viewId);
    if (spec && typeof spec.onActivate === "function") {
      spec.onActivate($("#v-" + viewId), store);
    }
    store.emit("view:changed", viewId);
  }

  store.on("nav:go", (viewId) => go(viewId));

  // ------------------------------------------------------------------ theme
  function applyTheme(t) {
    if (t === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.dataset.theme = t;
    const dark = t === "dark" || (t === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
    const btn = $("#theme-btn");
    if (btn) {
      btn.innerHTML = `<svg data-i="${dark ? "sun" : "moon"}" style="width:16px;height:16px" aria-hidden="true"></svg>`;
      btn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
      paintIcons(btn);
    }
    $$("#theme-seg button").forEach((b) => b.classList.toggle("on", b.dataset.v === t));
    try { localStorage.setItem("theme", t); } catch (e) { }
    setTimeout(() => store.emit("theme:changed", t), 20);
  }

  // ------------------------------------------------------------------ polling
  async function poll() {
    const P = store.job;
    if (P.busy) return;
    P.busy = true;
    try {
      const s = await api(`/api/status?log=${P.log}&res=${P.res}&err=${P.err}&hist=150`);
      P.hist = s.hist || [];
      store.emit("sys:update", { sys: s.sys || {}, hist: P.hist });
      if (s.job) handleJob(s.job);
    } catch (e) {
      /* server restarting */
    }
    P.busy = false;
  }

  function handleJob(j) {
    const P = store.job;
    if (j.run_dir !== P.runDir) {
      store.resetJob(j);
      if (j.kind === "screen" && (!store.RES.runDir || store.RES.runDir !== j.run_dir)) {
        store.RES = { rows: [], cfg: j.cfg, runDir: j.run_dir, status: j.state, live: true };
      }
      store.emit("job:reset", j);
      return; // next poll fetches from zero
    }
    if (j.logs.length) {
      P.log = j.logs[j.logs.length - 1].i;
      P.logs.push(...j.logs);
      store.emit("job:logs", j.logs);
    }
    if (j.errors.length) {
      P.err += j.errors.length;
      P.errors.push(...j.errors);
      store.emit("errors:update", P.errors);
      const last = j.errors[j.errors.length - 1];
      toast("Problem with " + (last.item || "a material"), last.msg, "error", 7000);
    }
    if (j.results.length) {
      P.res += j.results.length;
      if (j.kind === "screen" && store.RES.runDir === j.run_dir) {
        store.RES.rows.push(...j.results);
        store.RES.live = true;
        store.emit("results:update", store.RES);
      }
    }
    P.opt = j.opt || [];
    P.fmaxTarget = j.cfg?.fmax;
    P.state = j.state;

    views.forEach((v) => {
      if (typeof v.onStatus === "function") {
        v.onStatus(j, store);
      }
    });

    const finished = ["completed", "cancelled", "failed"].includes(j.state);
    if (finished && P.lastState && !["completed", "cancelled", "failed"].includes(P.lastState)) {
      onFinished(j);
    }
    P.lastState = j.state;
  }

  function onFinished(j) {
    const kind = j.state === "completed" ? "ok" : j.state === "failed" ? "error" : "warn";
    const d = j.done || {};
    toast(
      `${j.kind === "train" ? "Training" : "Screening"} ${j.state}`,
      j.kind === "train" ? "" : `${d.n_ok ?? 0} ok · ${d.n_err ?? 0} errors`,
      kind,
      9000
    );
    if (j.kind === "screen" && j.state !== "failed") {
      store.emit("run:load", { path: j.run_dir, jump: false });
    }
    store.emit("history:refresh");
  }

  // ------------------------------------------------------------------ global events & init
  function bindShellEvents() {
    document.addEventListener("click", (e) => {
      const n = e.target.closest(".nav");
      if (n) go(n.dataset.view);
      const g = e.target.closest("[data-goto]");
      if (g) { e.preventDefault(); go(g.dataset.goto); }
      const w = e.target.closest("[data-win]");
      if (w) api("/api/window", { action: w.dataset.win });
      const p = e.target.closest("[data-pick]");
      if (p) {
        const t = $("#" + p.dataset.target);
        api("/api/pick", { kind: p.dataset.pick, start: t.value }).then((r) => {
          if (r.path) { t.value = r.path; t.dispatchEvent(new Event("input")); }
        });
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key === "Enter" && $("#v-new")?.classList.contains("active")) {
        store.emit("new:start");
      }
      if (e.key === "Escape") store.emit("ui:escape");
    });

    const tb = $("#theme-btn");
    if (tb) {
      tb.onclick = () => {
        const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
        applyTheme(cur === "dark" ? "light" : "dark");
      };
    }
    $$("#theme-seg button").forEach((b) => (b.onclick = () => applyTheme(b.dataset.v)));
    window.addEventListener("resize", () => setTimeout(() => store.emit("window:resize"), 50));
  }

  async function init() {
    paintIcons();
    bindShellEvents();
    if (new URLSearchParams(location.search).get("frameless")) $("#app").classList.add("frameless");

    let th = "auto";
    try { th = localStorage.getItem("theme") || "auto"; } catch (e) { }

    const META = await api("/api/meta");
    META.examples = META.settings.examples_dir;
    store.META = META;

    applyTheme(META.settings.theme && th === "auto" ? META.settings.theme : th);

    views.forEach((v) => {
      const root = ensureViewDOM(v);
      if (typeof v.render === "function") v.render(root, store);
    });

    enhanceA11y();
    store.emit("app:ready", store);
    if (window.MatOnboarding && typeof window.MatOnboarding.init === "function") {
      window.MatOnboarding.init(store, window.Core);
    }
    setInterval(poll, 800);
    poll();
    store.emit("engine:check", { quiet: true });
  }

  window.MatOnboarding = window.MatOnboarding || {};
  window.Core = {
    $, $$, esc, fmtNum, fmtTime, api, toast, ICONS, paintIcons, kv, css, prepCanvas,
    paramTip, sliderHTML, bindSliders, registerView, go, applyTheme, enhanceA11y, init,
  };
})();
