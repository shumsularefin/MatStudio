/* MatScreen Studio — Model Lab view */
"use strict";

(() => {
  const { $, $$, esc, fmtNum, fmtTime, api, toast, kv, css, prepCanvas, registerView } = window.Core;
  const store = window.Store;

  const LAB_TIPS = {
    "lab-fcol": "Column name in your CSV/XLSX that contains the chemical formulas.",
    "lab-tcol": "Column name of the property you want to predict.",
    "lab-task": "Regression predicts a number (e.g. band gap); classification predicts a category.",
    "hp-n": "Number of trees or boosting iterations (more can improve accuracy, slower to train).",
    "hp-depth": "Maximum depth of each tree; leave blank for unlimited depth.",
    "hp-lr": "Step size for gradient boosting (smaller values need more trees).",
    "hp-k": "Number of nearest neighbours used by k-NN.",
    "hp-hidden": "Comma-separated neuron counts for MLP hidden layers (e.g. 128,64).",
    "hp-cv": "Number of cross-validation folds used to estimate out-of-sample error.",
  };

  function applyLabTooltips(root) {
    Object.entries(LAB_TIPS).forEach(([id, tip]) => {
      const el = $("#" + id, root);
      if (!el) return;
      const lbl = el.closest(".field")?.querySelector("label");
      if (lbl && !lbl.title) lbl.title = tip;
      if (!el.title) el.title = tip;
    });
  }

  async function loadCustomModels() {
    const META = store.META;
    const ms = await api("/api/custom_models", {}).catch(() => []);
    store.customModels = ms;
    $("#lab-list").innerHTML = ms.length
      ? ms.map((m) => `<div class="li" style="padding:9px 12px"><div class="grow"><b>${esc(m.name)}</b><div class="hint">${esc(m.task)} · ${esc(META.algorithms[m.algorithm] || m.algorithm)} · n=${m.n} · ${m.task === "regression" ? "MAE " + fmtNum(m.MAE, 3) + " · R² " + fmtNum(m.R2, 3) : "acc " + fmtNum(m.accuracy, 3)}</div></div></div>`).join("")
      : '<span class="hint">No custom models yet.</span>';
    store.emit("custom_models:loaded", ms);
  }

  function drawParity(pts) {
    const cv = $("#lab-parity");
    cv.classList.remove("hidden");
    const [g, w, h] = prepCanvas(cv);
    const all = pts.flat();
    const lo = Math.min(...all), hi = Math.max(...all);
    const m = 30;
    const X = (v) => m + (w - m - 8) * (v - lo) / (hi - lo || 1);
    const Y = (v) => h - m - (h - m - 8) * (v - lo) / (hi - lo || 1);
    g.strokeStyle = css("--line-2");
    g.beginPath();
    g.moveTo(X(lo), Y(lo));
    g.lineTo(X(hi), Y(hi));
    g.stroke();
    g.fillStyle = css("--accent");
    g.globalAlpha = 0.45;
    pts.forEach(([a, b]) => {
      g.beginPath();
      g.arc(X(a), Y(b), 2.2, 0, 7);
      g.fill();
    });
    g.globalAlpha = 1;
    g.fillStyle = css("--muted");
    g.font = "11px " + css("--font");
    g.fillText("true →", w - 50, h - 8);
    g.fillText("predicted (cross-validated)", m, 12);
  }

  function updateLab(j) {
    const p = j.progress || {};
    $("#lab-bar").style.width = (j.state === "completed" ? 100 : p.pct || 0) + "%";
    $("#lab-stage").textContent = `${j.state} · ${p.stage || ""} ${p.eta_s ? "· " + fmtTime(p.eta_s) + " left" : ""}`;
    const r = j.train_result;
    const tag = r ? (r.path || "lite") + j.run_dir : "";
    if (r && $("#lab-res").dataset.done !== tag) {
      $("#lab-res").dataset.done = tag;
      if (r.lite_card) {
        $("#lab-res").innerHTML = `<div class="ok">Lite model retrained: accuracy ${(100 * r.lite_card.classification_accuracy).toFixed(1)} %, MAE ${r.lite_card.gap_MAE_nonmetals_eV.toFixed(2)} eV</div>`;
        store.emit("engine:check", { quiet: true });
        return;
      }
      $("#lab-res").innerHTML = r.task === "regression"
        ? kv([["MAE", fmtNum(r.MAE, 4)], ["RMSE", fmtNum(r.RMSE, 4)], ["R²", fmtNum(r.R2, 3)], ["Samples", r.n], ["Saved as", esc(r.name)]])
        : kv([["Accuracy", (100 * r.accuracy).toFixed(1) + " %"], ["Samples", r.n], ["Classes", esc(r.labels.join(", "))], ["Saved as", esc(r.name)]]);
      if (r.parity) drawParity(r.parity);
      loadCustomModels();
    }
  }

  store.on("doctor:updated", (d) => {
    const lc = d?.lite_card;
    if ($("#lite-card")) {
      $("#lite-card").innerHTML = lc
        ? `Trained ${esc(lc.trained)} · ${esc(lc.dataset)}<br>CV accuracy metal/non-metal <b>${(100 * lc.classification_accuracy).toFixed(1)} %</b> · gap MAE <b>${lc.gap_MAE_nonmetals_eV.toFixed(2)} eV</b>`
        : "Not trained yet — trains automatically on first use (~2 min).";
    }
  });

  registerView({
    id: "lab",
    label: "Model Lab",
    icon: "flask",
    group: "TOOLS",
    render(root) {
      const META = store.META;
      const F = store.form;
      $("#lab-algs").innerHTML = Object.entries(META.algorithms).map(([k, v]) => `<div class="tile ${k === F.labAlg ? "on" : ""}" data-a="${k}"><b>${esc(v)}</b></div>`).join("");
      $$("#lab-algs .tile").forEach((t) => (t.onclick = () => {
        F.labAlg = t.dataset.a;
        $$("#lab-algs .tile").forEach((x) => x.classList.toggle("on", x === t));
      }));

      $("#lab-train").onclick = async () => {
        const cfg = {
          kind: "train",
          csv_path: $("#lab-csv").value.trim(),
          formula_column: $("#lab-fcol").value.trim(),
          target_column: $("#lab-tcol").value.trim(),
          task: $("#lab-task").value,
          algorithm: F.labAlg,
          cv_folds: +$("#hp-cv").value,
          model_name: $("#lab-name").value.trim() || $("#lab-tcol").value.trim(),
          hp: {
            n_estimators: +$("#hp-n").value,
            max_depth: $("#hp-depth").value,
            learning_rate: +$("#hp-lr").value,
            n_neighbors: +$("#hp-k").value,
            hidden: $("#hp-hidden").value,
          },
          run_name: "train_" + ($("#lab-name").value.trim() || $("#lab-tcol").value.trim() || "model"),
          output_dir: META.settings.output_dir,
        };
        if (!cfg.csv_path || !cfg.target_column) return toast("Choose a CSV and the target column", "", "warn");
        try {
          await api("/api/run", cfg);
          $("#lab-res").innerHTML = "";
          $("#lab-parity").classList.add("hidden");
          toast("Training started", "", "info");
        } catch (e) {
          toast("Could not start", e.message, "error");
        }
      };

      $("#lite-retrain").onclick = async () => {
        if (!confirm("Retrain the built-in Lite band-gap model (≈2–3 min)?")) return;
        try {
          await api("/api/run", {
            kind: "train",
            retrain_lite: true,
            cv_folds: 5,
            hp: { n_estimators: 300 },
            run_name: "retrain_lite",
            output_dir: META.settings.output_dir,
          });
          store.emit("nav:go", "monitor");
        } catch (e) {
          toast("Could not start", e.message, "error");
        }
      };

      applyLabTooltips(root);
      loadCustomModels();
    },
    onActivate() {
      loadCustomModels();
    },
    onStatus(j) {
      if (j.kind === "train") updateLab(j);
    },
  });
})();
