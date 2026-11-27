/* MatScreen Studio — History view */
"use strict";

(() => {
  const { $, $$, esc, api, registerView } = window.Core;
  const store = window.Store;

  async function loadHistory() {
    const META = store.META;
    const runs = await api("/api/runs").catch(() => []);
    $("#hist").innerHTML = runs.length
      ? runs.map((r) => `<div class="li"><div class="grow"><b>${esc(r.name)}</b>
        <div class="hint">${new Date(r.mtime * 1000).toLocaleString()} · ${esc(r.kind || "screen")} · ${esc(r.tier || "")} · ${esc((r.apps || []).map((a) => META.applications[a]?.name || a).join(", "))}${r.n !== undefined && r.n !== null ? ` · ${r.n} results` : ""}</div>
        <div class="hint mono">${esc(r.path)}</div></div><span class="pill ${esc(r.status)}">${esc(r.status)}</span>
        ${r.kind !== "train" ? `<button class="btn sm" data-load="${esc(r.path)}" ${r.status === "incomplete" ? "disabled" : ""}>Open</button>` : ""}<button class="btn sm" data-open="${esc(r.path)}">Folder</button></div>`).join("")
      : `<div class="empty"><div class="big">◷</div>No runs yet.</div>`;
    $$("#hist [data-load]").forEach((b) => (b.onclick = () => store.emit("run:load", { path: b.dataset.load, jump: true })));
    $$("#hist [data-open]").forEach((b) => (b.onclick = () => api("/api/open", { path: b.dataset.open })));
  }

  store.on("history:refresh", loadHistory);

  registerView({
    id: "history",
    label: "History",
    icon: "clock",
    group: "WORKSPACE",
    render() {
      $("#hist-refresh").onclick = loadHistory;
    },
    onActivate() {
      loadHistory();
    },
  });
})();
