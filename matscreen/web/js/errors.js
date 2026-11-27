/* MatScreen Studio — Error Log view */
"use strict";

(() => {
  const { $, esc, api, toast, registerView } = window.Core;
  const store = window.Store;

  function renderErrors() {
    const P = store.job;
    const n = P.errors.length;
    $("#nb-err").classList.toggle("hidden", !n);
    $("#nb-err").textContent = n;
    $("#err-open").disabled = !P.runDir;
    $("#errs").innerHTML = n
      ? P.errors.slice().reverse().map((e) => `<div class="err-item"><div class="row"><b>${esc(e.item || "")}</b><span class="grow"></span><span class="hint">${new Date(e.t * 1000).toLocaleTimeString()}</span></div>
        <div style="margin-top:4px">${esc(e.msg)}</div>${e.tb ? `<details><summary class="hint" style="cursor:pointer;margin-top:6px">technical details</summary><pre>${esc(e.tb)}</pre></details>` : ""}</div>`).join("")
      : `<div class="empty"><div class="big">✓</div>No errors in the current run.</div>`;
  }

  store.on("errors:update", renderErrors);
  store.on("job:reset", renderErrors);

  registerView({
    id: "errors",
    label: "Error Log",
    icon: "alert",
    group: "SYSTEM",
    render() {
      $("#err-open").onclick = () => api("/api/open", { path: store.job.runDir + "\\errors.log" }).catch(() => toast("No errors.log yet", "the run has had no errors", "info"));
      $("#err-copy").onclick = () => {
        navigator.clipboard.writeText(store.job.errors.map((e) => `${e.item}: ${e.msg}\n${e.tb}`).join("\n\n"));
        toast("Copied", "", "ok");
      };
      renderErrors();
    },
  });
})();
