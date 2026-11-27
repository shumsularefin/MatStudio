/* MatScreen Studio — shared state & event bus */
"use strict";

(() => {
  const listeners = new Map();

  const store = {
    META: null,
    DOCTOR: null,
    RES: { rows: [], cfg: null, runDir: null, status: null, live: false },
    customModels: [],
    form: {
      source: "structures",
      apps: ["solar"],
      tier: "small",
      models: null,
      polymorphs: ["Pnma"],
      sites: { A: "La,Pr,Nd,Sm,Gd", B: "Ni,Cu,Co" },
      appParams: {},
      global: {},
      plugins: {},
      custom: [],
      scan: null,
      labAlg: "random_forest",
    },
    job: {
      log: 0,
      res: 0,
      err: 0,
      runDir: null,
      kind: null,
      logs: [],
      errors: [],
      state: "idle",
      lastState: null,
      busy: false,
      opt: [],
      hist: [],
      fmaxTarget: null,
    },

    on(event, fn) {
      if (!listeners.has(event)) listeners.set(event, new Set());
      listeners.get(event).add(fn);
      return () => store.off(event, fn);
    },

    off(event, fn) {
      const set = listeners.get(event);
      if (set) set.delete(fn);
    },

    emit(event, data) {
      const set = listeners.get(event);
      if (!set) return;
      set.forEach((fn) => {
        try {
          fn(data, store);
        } catch (err) {
          console.error(`[store] listener error for "${event}":`, err);
        }
      });
    },

    resetJob(j) {
      Object.assign(store.job, {
        runDir: j.run_dir,
        kind: j.kind,
        log: 0,
        res: 0,
        err: 0,
        logs: [],
        errors: [],
        lastState: null,
      });
    },
  };

  window.Store = store;
})();
