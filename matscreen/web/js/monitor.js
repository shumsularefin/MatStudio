/* MatScreen Studio — Live Monitor view */
"use strict";

(() => {
  const { $, $$, esc, fmtTime, api, toast, paintIcons, css, prepCanvas, registerView } = window.Core;
  const store = window.Store;

  function setState(state) {
    const el = $("#tb-state");
    if (!el) return;
    el.className = "pill " + state;
    el.innerHTML = `<span class="dot"></span><span>${esc(state[0].toUpperCase() + state.slice(1))}</span>`;
  }

  function logMatch(lv, f) {
    return f === "all" || lv === f || (f === "engine" && (lv === "engine" || lv === "stderr" || lv === "debug")) || (f === "warn" && lv === "warn");
  }

  function appendLogs(logs) {
    const box = $("#log");
    if (!box) return;
    const filt = $("#log-filter .on")?.dataset.v || "all";
    const frag = document.createDocumentFragment();
    logs.forEach((l) => {
      const d = document.createElement("div");
      const sub = l.level === "info" && /^\s{2}/.test(l.msg);
      d.className = "tl " + l.level + (sub ? " sub" : "");
      d.dataset.lv = l.level;
      d.innerHTML = `<span class="ts">${new Date(l.t * 1000).toLocaleTimeString([], { hour12: false })}</span><span class="m">${esc(l.msg.trim())}</span>`;
      if (!logMatch(l.level, filt)) d.style.display = "none";
      frag.appendChild(d);
    });
    box.appendChild(frag);
    while (box.childElementCount > 4000) box.firstChild.remove();
    if ($("#log-follow")?.checked) box.scrollTop = box.scrollHeight;
  }

  function drawCPU() {
    const cv = $("#cpu-chart");
    if (!cv || !cv.clientWidth) return;
    const [g, w, h] = prepCanvas(cv);
    const H = store.job.hist || [];
    const n = 150;
    g.strokeStyle = css("--line");
    g.lineWidth = 1;
    [0, 50, 100].forEach((y) => {
      const yy = 6 + (h - 12) * (1 - y / 100);
      g.beginPath();
      g.moveTo(0, yy);
      g.lineTo(w, yy);
      g.stroke();
    });
    const line = (key, col, fill) => {
      if (H.length < 2) return;
      g.beginPath();
      H.forEach((p, i) => {
        const x = w - (H.length - 1 - i) * (w / (n - 1));
        const y = 6 + (h - 12) * (1 - (p[key] || 0) / 100);
        i ? g.lineTo(x, y) : g.moveTo(x, y);
      });
      g.strokeStyle = col;
      g.lineWidth = 1.8;
      g.stroke();
      if (fill) {
        g.lineTo(w, h);
        g.lineTo(w - (H.length - 1) * (w / (n - 1)), h);
        g.closePath();
        g.fillStyle = fill;
        g.fill();
      }
    };
    line("ram", css("--green"));
    line("cpu", css("--accent"), css("--accent-soft"));
    line("proc_cpu", css("--blue"));
  }

  function drawConv() {
    const cv = $("#conv-chart");
    if (!cv || !cv.clientWidth) return;
    const [g, w, h] = prepCanvas(cv);
    const pts = (store.job.opt || []).filter((p) => p[1] > 0);
    const L = 40, B = 22, T = 8;
    g.font = "11px " + css("--mono");
    g.fillStyle = css("--muted");
    g.strokeStyle = css("--line");
    g.lineWidth = 1;
    const lo = -3, hi = 2; // log10 fmax range 1e-3 .. 1e2
    for (let e = lo; e <= hi; e++) {
      const y = T + (h - T - B) * (1 - (e - lo) / (hi - lo));
      g.beginPath();
      g.moveTo(L, y);
      g.lineTo(w, y);
      g.stroke();
      g.fillText(`1e${e}`, 4, y + 4);
    }
    if (!pts.length) {
      g.fillStyle = css("--faint");
      g.fillText("waiting for a structure relaxation…", L + 14, h / 2);
      return;
    }
    const maxS = Math.max(20, pts[pts.length - 1][0]);
    const X = (s) => L + (w - L - 8) * (s / maxS);
    const Y = (f) => T + (h - T - B) * (1 - (Math.log10(Math.max(f, 1e-3)) - lo) / (hi - lo));
    if (store.job.fmaxTarget) {
      g.setLineDash([5, 4]);
      g.strokeStyle = css("--green");
      g.beginPath();
      g.moveTo(L, Y(store.job.fmaxTarget));
      g.lineTo(w, Y(store.job.fmaxTarget));
      g.stroke();
      g.setLineDash([]);
    }
    g.beginPath();
    pts.forEach((p, i) => (i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1]))));
    g.strokeStyle = css("--accent");
    g.lineWidth = 2;
    g.stroke();
    const last = pts[pts.length - 1];
    g.fillStyle = css("--accent");
    g.beginPath();
    g.arc(X(last[0]), Y(last[1]), 3.5, 0, 7);
    g.fill();
    g.fillStyle = css("--muted");
    g.fillText(`step ${last[0]}  ·  fmax ${last[1].toExponential(2)} eV/Å  ·  E ${last[2].toFixed(3)} eV`, L + 6, h - 6);
  }

  function drawCharts() {
    drawCPU();
    drawConv();
  }

  function updateSys(s) {
    if (s.cpu !== undefined) {
      $("#mm-cpu").style.width = s.cpu + "%";
      $("#mm-cpu-v").textContent = Math.round(s.cpu) + "%";
      $("#mm-ram").style.width = s.ram_pct + "%";
      $("#mm-ram-v").textContent = Math.round(s.ram_pct) + "%";
      $("#c-cpu").innerHTML = Math.round(s.cpu) + "<small>%</small>";
      $("#c-proc").innerHTML = s.proc_cpu !== undefined ? Math.round(s.proc_cpu) + "<small>%</small>" : "–";
      $("#c-ram").innerHTML = `${s.ram_used_gb}<small>/ ${s.ram_total_gb} GB</small>`;
      $("#c-thr").textContent = s.proc_threads ?? "–";
      const cores = $("#cores");
      if (cores.childElementCount !== (s.per_core || []).length) {
        cores.innerHTML = (s.per_core || []).map(() => "<div><i></i></div>").join("");
      }
      (s.per_core || []).forEach((v, i) => (cores.children[i].firstChild.style.height = v + "%"));
    }
    if ($("#v-monitor")?.classList.contains("active")) drawCPU();
  }

  function updateMonitor(j) {
    const p = j.progress || {};
    const running = ["starting", "running", "paused", "cancelling"].includes(j.state);
    setState(j.state);
    const pct = Math.min(100, p.pct || (j.state === "completed" ? 100 : 0));
    const shown = j.state === "completed" ? 100 : pct;
    $("#m-pct").textContent = Math.floor(shown) + "%";
    $("#ring-fg").style.strokeDashoffset = 314.16 * (1 - shown / 100);
    $("#nb-pct").classList.toggle("hidden", !running);
    $("#nb-pct").textContent = Math.floor(pct) + "%";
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
      const rows = store.RES.runDir === j.run_dir ? store.RES.rows : [];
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
    $("#btn-folder").disabled = false;
    $("#btn-view-res").disabled = j.kind !== "screen";
    $("#ts-text").textContent = running ? `${j.state === "paused" ? "Paused" : "Screening"}… ${j.current_item || ""}` : `${j.state}`;
    $("#ts-k").textContent = running ? `${Math.floor(pct)}% · ${fmtTime(p.eta_s)} left · ${j.n_errors} errors` : `${j.n_results} results · ${j.n_errors} errors`;
    $("#term-status .spin").style.visibility = running && j.state !== "paused" ? "visible" : "hidden";
    $("#conv-label").textContent = j.opt_label ? j.opt_label.replace("|", " · ") : "–";
    drawConv();
  }

  store.on("job:reset", () => { if ($("#log")) $("#log").innerHTML = ""; });
  store.on("job:logs", appendLogs);
  store.on("sys:update", ({ sys }) => updateSys(sys));
  store.on("theme:changed", () => setTimeout(drawCharts, 20));
  store.on("window:resize", drawCharts);

  registerView({
    id: "monitor",
    label: "Live Monitor",
    icon: "pulse",
    group: "WORKSPACE",
    render() {
      $("#btn-pause").onclick = () => api("/api/control", { action: store.job.lastState === "paused" ? "resume" : "pause" });
      $("#btn-cancel").onclick = () => {
        if (confirm("Cancel the running calculation? Results finished so far are kept.")) api("/api/control", { action: "cancel" });
      };
      $("#btn-folder").onclick = () => store.job.runDir && api("/api/open", { path: store.job.runDir }).catch((e) => toast("Cannot open", e.message, "error"));
      $("#btn-view-res").onclick = () => store.emit("nav:go", "results");

      $$("#log-filter button").forEach((b) => (b.onclick = () => {
        $$("#log-filter button").forEach((x) => x.classList.toggle("on", x === b));
        $$("#log .tl").forEach((d) => (d.style.display = logMatch(d.dataset.lv, b.dataset.v) ? "" : "none"));
      }));
      $("#log-copy").onclick = () => {
        navigator.clipboard.writeText(store.job.logs.map((l) => `[${new Date(l.t * 1000).toLocaleTimeString()}] ${l.level} ${l.msg}`).join("\n"));
        toast("Log copied", "", "ok");
      };
    },
    onActivate() {
      setTimeout(drawCharts, 30);
    },
    onStatus(j) {
      updateMonitor(j);
    },
  });
})();
