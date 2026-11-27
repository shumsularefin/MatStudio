/* MatScreen Studio — Offline Canvas chart library (zero-CDN) */
"use strict";

(() => {
  const PALETTE = ["#D97757", "#0A7AFF", "#2FA84F", "#E8940C", "#E5483D", "#8B5CF6", "#06B6D4", "#EC4899"];

  function theme() {
    const cs = getComputedStyle(document.documentElement);
    const v = (k, fb) => cs.getPropertyValue(k).trim() || fb;
    return {
      accent: v("--accent", "#D97757"),
      accent2: v("--accent-2", "#C15F3C"),
      text: v("--text", v("--ink", "#1F1E1D")),
      muted: v("--muted", "#74726C"),
      line: v("--line", "rgba(31,30,29,0.09)"),
      line2: v("--line-2", "rgba(31,30,29,0.16)"),
      card: v("--card", "#FFFFFF"),
      green: v("--green", "#2FA84F"),
      blue: v("--blue", "#0A7AFF"),
      amber: v("--amber", "#E8940C"),
      red: v("--red", "#E5483D"),
      font: v("--font", "system-ui, -apple-system, sans-serif"),
      mono: v("--mono", "monospace"),
    };
  }

  function prepCanvas(canvas, fallbackH = 260) {
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(200, canvas.clientWidth || canvas.parentElement?.clientWidth || 480);
    const attrH = Number(canvas.getAttribute("height"));
    const h = Math.max(140, attrH || canvas.clientHeight || fallbackH);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.height = h + "px";
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx, w, h };
  }

  function getTooltip() {
    let tip = document.getElementById("matcharts-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.id = "matcharts-tooltip";
      Object.assign(tip.style, {
        position: "fixed",
        zIndex: "9999",
        pointerEvents: "none",
        display: "none",
        background: "var(--card, #fff)",
        color: "var(--text, var(--ink, #1F1E1D))",
        border: "1px solid var(--line-2, var(--line, rgba(0,0,0,0.14)))",
        borderRadius: "8px",
        padding: "7px 10px",
        fontSize: "12px",
        lineHeight: "1.4",
        boxShadow: "0 8px 24px rgba(0,0,0,0.16)",
        maxWidth: "280px",
        whiteSpace: "nowrap",
      });
      document.body.appendChild(tip);
    }
    return tip;
  }

  function showTooltip(ev, html) {
    const tip = getTooltip();
    tip.innerHTML = html;
    tip.style.display = "block";
    const pad = 12;
    const rect = tip.getBoundingClientRect();
    let x = ev.clientX + pad;
    let y = ev.clientY + pad;
    if (x + rect.width > window.innerWidth - 8) x = ev.clientX - rect.width - pad;
    if (y + rect.height > window.innerHeight - 8) y = ev.clientY - rect.height - pad;
    tip.style.left = Math.max(6, x) + "px";
    tip.style.top = Math.max(6, y) + "px";
  }

  function hideTooltip() {
    const tip = document.getElementById("matcharts-tooltip");
    if (tip) tip.style.display = "none";
  }

  function escHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function fmtTick(v) {
    if (!Number.isFinite(v)) return "";
    if (Math.abs(v) < 1e-12) return "0";
    const a = Math.abs(v);
    if (a >= 1e4 || a < 1e-3) return v.toExponential(1);
    if (a >= 100) return String(Math.round(v));
    if (a >= 10) return String(+v.toFixed(1));
    return String(+v.toFixed(2));
  }

  function niceTicks(minIn, maxIn, count = 5, integerOnly = false) {
    let min = minIn;
    let max = maxIn;
    if (!Number.isFinite(min) || !Number.isFinite(max)) return { min: 0, max: 1, ticks: [0, 0.5, 1] };
    if (min === max) {
      const d = Math.abs(min) * 0.1 || 1;
      min -= d;
      max += d;
    }
    if (min > max) [min, max] = [max, min];
    const span = max - min;
    const rawStep = span / Math.max(2, count);
    const pow = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const frac = rawStep / pow;
    let niceFrac = 1;
    if (frac <= 1) niceFrac = 1;
    else if (frac <= 2) niceFrac = 2;
    else if (frac <= 5) niceFrac = 5;
    else niceFrac = 10;
    let step = niceFrac * pow;
    if (integerOnly && step < 1) step = 1;

    const niceMin = Math.floor(min / step) * step;
    const niceMax = Math.ceil(max / step) * step;
    const ticks = [];
    for (let t = niceMin; t <= niceMax + step * 0.25; t += step) {
      ticks.push(+t.toPrecision(10));
    }
    return { min: niceMin, max: niceMax, ticks, step };
  }

  function drawEmpty(ctx, w, h, msg, t) {
    ctx.fillStyle = t.muted;
    ctx.font = `12.5px ${t.font}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(msg || "No numeric data to plot", w / 2, h / 2);
  }

  function drawAxes(ctx, pad, pw, ph, xTicks, yTicks, xLabel, yLabel, t) {
    const x0 = pad.l;
    const y0 = pad.t;
    const x1 = x0 + pw;
    const y1 = y0 + ph;

    // Gridlines
    ctx.strokeStyle = t.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    xTicks.ticks.forEach((tv) => {
      const px = x0 + ((tv - xTicks.min) / (xTicks.max - xTicks.min || 1)) * pw;
      ctx.moveTo(px, y0);
      ctx.lineTo(px, y1);
    });
    yTicks.ticks.forEach((tv) => {
      const py = y1 - ((tv - yTicks.min) / (yTicks.max - yTicks.min || 1)) * ph;
      ctx.moveTo(x0, py);
      ctx.lineTo(x1, py);
    });
    ctx.stroke();

    // Axis lines
    ctx.strokeStyle = t.line2;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x0, y1);
    ctx.lineTo(x1, y1);
    ctx.stroke();

    // Tick labels
    ctx.fillStyle = t.muted;
    ctx.font = `11px ${t.mono}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    xTicks.ticks.forEach((tv) => {
      const px = x0 + ((tv - xTicks.min) / (xTicks.max - xTicks.min || 1)) * pw;
      ctx.fillText(fmtTick(tv), px, y1 + 6);
    });

    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    yTicks.ticks.forEach((tv) => {
      const py = y1 - ((tv - yTicks.min) / (yTicks.max - yTicks.min || 1)) * ph;
      ctx.fillText(fmtTick(tv), x0 - 7, py);
    });

    // Axis titles
    ctx.fillStyle = t.text;
    ctx.font = `600 11.5px ${t.font}`;
    if (xLabel) {
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText(xLabel, x0 + pw / 2, pad.t + ph + pad.b - 4);
    }
    if (yLabel) {
      ctx.save();
      ctx.translate(14, y0 + ph / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      ctx.fillText(yLabel, 0, 0);
      ctx.restore();
    }
  }

  function bindHover(canvas, onMove, onClick) {
    if (canvas._mcBound) return;
    canvas._mcBound = true;
    canvas.addEventListener("mousemove", (ev) => {
      const st = canvas._mcState;
      if (!st || !st.onMove) return;
      const rect = canvas.getBoundingClientRect();
      st.onMove(ev.clientX - rect.left, ev.clientY - rect.top, ev);
    });
    canvas.addEventListener("mouseleave", () => {
      hideTooltip();
      const st = canvas._mcState;
      if (st && st.onLeave) st.onLeave();
    });
    canvas.addEventListener("click", (ev) => {
      const st = canvas._mcState;
      if (!st || !st.onClick) return;
      const rect = canvas.getBoundingClientRect();
      st.onClick(ev.clientX - rect.left, ev.clientY - rect.top, ev);
    });
  }

  function computePareto(items, sense = ["max", "max"]) {
    const sx = sense[0] === "min" ? -1 : 1;
    const sy = sense[1] === "min" ? -1 : 1;
    const front = new Set();
    for (let i = 0; i < items.length; i++) {
      const a = items[i];
      let dominated = false;
      for (let j = 0; j < items.length; j++) {
        if (i === j) continue;
        const b = items[j];
        const bx = b.x * sx, ax = a.x * sx;
        const by = b.y * sy, ay = a.y * sy;
        if (bx >= ax && by >= ay && (bx > ax || by > ay)) {
          dominated = true;
          break;
        }
      }
      if (!dominated) front.add(i);
    }
    return front;
  }

  // ------------------------------------------------------------------ 1. SCATTER
  function scatter(canvas, points, opts = {}) {
    if (!canvas) return;
    const t = theme();
    const { ctx, w, h } = prepCanvas(canvas, 280);
    const {
      xLabel = "",
      yLabel = "",
      colorKey = null,
      paretoFront = false,
      paretoSense = ["max", "max"],
      onClick = null,
    } = opts;

    const valid = (points || [])
      .map((p, idx) => ({
        x: Number(p?.x),
        y: Number(p?.y),
        label: p?.label ?? p?.name ?? p?.formula ?? `#${idx + 1}`,
        cval: colorKey ? (p?.[colorKey] ?? p?.meta?.[colorKey] ?? null) : null,
        raw: p,
        idx,
      }))
      .filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));

    if (!valid.length) {
      canvas._mcState = {};
      return drawEmpty(ctx, w, h, "No valid (x, y) points", t);
    }

    // Color mapping
    let colorFn = () => t.blue;
    const legendItems = [];
    if (colorKey) {
      const vals = valid.map((p) => p.cval).filter((v) => v !== null && v !== undefined && v !== "");
      const allNum = vals.length > 0 && vals.every((v) => typeof v === "number" && Number.isFinite(v));
      if (allNum) {
        const cMin = Math.min(...vals);
        const cMax = Math.max(...vals);
        colorFn = (p) => {
          if (typeof p.cval !== "number" || !Number.isFinite(p.cval)) return t.muted;
          const u = cMax === cMin ? 0.5 : (p.cval - cMin) / (cMax - cMin);
          const r = Math.round(10 + u * (217 - 10));
          const g = Math.round(122 + u * (119 - 122));
          const b = Math.round(255 + u * (87 - 255));
          return `rgb(${r},${g},${b})`;
        };
      } else {
        const cats = [...new Set(vals.map(String))];
        const catMap = new Map();
        const fixed = { Metal: t.amber, Semiconductor: t.green, Insulator: t.blue };
        cats.forEach((c, i) => {
          const col = fixed[c] || PALETTE[i % PALETTE.length];
          catMap.set(c, col);
          legendItems.push({ label: c, color: col });
        });
        colorFn = (p) => (p.cval != null ? catMap.get(String(p.cval)) || t.muted : t.muted);
      }
    }

    // Pareto front set (indices into `valid`)
    let frontSet = new Set();
    if (paretoFront === true) {
      frontSet = computePareto(valid, paretoSense);
    } else if (Array.isArray(paretoFront)) {
      const rawSet = new Set(paretoFront);
      valid.forEach((p, i) => {
        if (rawSet.has(p.raw) || rawSet.has(p.idx) || rawSet.has(i)) frontSet.add(i);
      });
    }

    const xs = valid.map((p) => p.x);
    const ys = valid.map((p) => p.y);
    const xTicks = niceTicks(Math.min(...xs), Math.max(...xs), 5);
    const yTicks = niceTicks(Math.min(...ys), Math.max(...ys), 5);

    const pad = { l: 56, r: 18, t: legendItems.length || frontSet.size ? 28 : 16, b: xLabel ? 42 : 28 };
    const pw = Math.max(40, w - pad.l - pad.r);
    const ph = Math.max(40, h - pad.t - pad.b);
    const toX = (v) => pad.l + ((v - xTicks.min) / (xTicks.max - xTicks.min || 1)) * pw;
    const toY = (v) => pad.t + ph - ((v - yTicks.min) / (yTicks.max - yTicks.min || 1)) * ph;

    function drawFrame(hoverIdx = -1) {
      ctx.clearRect(0, 0, w, h);
      drawAxes(ctx, pad, pw, ph, xTicks, yTicks, xLabel, yLabel, t);

      // Legend at top right
      let lx = pad.l + pw;
      ctx.font = `11px ${t.font}`;
      ctx.textBaseline = "middle";
      if (frontSet.size) {
        const lbl = "Pareto front";
        const tw = ctx.measureText(lbl).width;
        lx -= tw;
        ctx.fillStyle = t.text;
        ctx.textAlign = "left";
        ctx.fillText(lbl, lx, 12);
        lx -= 14;
        ctx.strokeStyle = t.accent;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(lx + 4, 12, 4, 0, Math.PI * 2);
        ctx.stroke();
        lx -= 12;
      }
      legendItems.slice(0, 5).forEach((item) => {
        const tw = ctx.measureText(item.label).width;
        lx -= tw;
        ctx.fillStyle = t.muted;
        ctx.textAlign = "left";
        ctx.fillText(item.label, lx, 12);
        lx -= 12;
        ctx.fillStyle = item.color;
        ctx.beginPath();
        ctx.arc(lx + 4, 12, 4, 0, Math.PI * 2);
        ctx.fill();
        lx -= 10;
      });

      // Pareto front polyline
      if (frontSet.size > 1) {
        const frontPts = [...frontSet].map((i) => valid[i]).sort((a, b) => a.x - b.x);
        ctx.save();
        ctx.strokeStyle = t.accent;
        ctx.lineWidth = 1.75;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        frontPts.forEach((p, k) => {
          const px = toX(p.x), py = toY(p.y);
          if (k === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();
        ctx.restore();
      }

      // Points
      valid.forEach((p, i) => {
        const px = toX(p.x);
        const py = toY(p.y);
        const isFront = frontSet.has(i);
        const isHover = i === hoverIdx;
        p._px = px;
        p._py = py;

        ctx.beginPath();
        ctx.arc(px, py, isHover ? 6.5 : isFront ? 5 : 4, 0, Math.PI * 2);
        ctx.fillStyle = isFront && !colorKey ? t.accent : colorFn(p);
        ctx.globalAlpha = isFront || isHover ? 0.95 : 0.72;
        ctx.fill();
        ctx.globalAlpha = 1;

        if (isFront) {
          ctx.lineWidth = 2;
          ctx.strokeStyle = t.accent;
          ctx.stroke();
        }
        if (isHover) {
          ctx.beginPath();
          ctx.arc(px, py, 9, 0, Math.PI * 2);
          ctx.lineWidth = 1.5;
          ctx.strokeStyle = t.text;
          ctx.stroke();
        }
      });
    }

    drawFrame(-1);

    const findNearest = (mx, my) => {
      let best = -1;
      let bestD2 = 16 * 16;
      for (let i = 0; i < valid.length; i++) {
        const dx = valid[i]._px - mx;
        const dy = valid[i]._py - my;
        const d2 = dx * dx + dy * dy;
        if (d2 < bestD2) {
          bestD2 = d2;
          best = i;
        }
      }
      return best;
    };

    bindHover(canvas);
    canvas._mcState = {
      onMove(mx, my, ev) {
        const idx = findNearest(mx, my);
        drawFrame(idx);
        canvas.style.cursor = idx >= 0 && onClick ? "pointer" : "default";
        if (idx >= 0) {
          const p = valid[idx];
          const lines = [`<b>${escHtml(p.label)}</b>`];
          lines.push(`${escHtml(xLabel || "x")}: <b>${fmtTick(p.x)}</b>`);
          lines.push(`${escHtml(yLabel || "y")}: <b>${fmtTick(p.y)}</b>`);
          if (colorKey && p.cval !== null && p.cval !== undefined) {
            lines.push(`${escHtml(colorKey)}: ${escHtml(typeof p.cval === "number" ? fmtTick(p.cval) : p.cval)}`);
          }
          if (frontSet.has(idx)) lines.push(`<span style="color:var(--accent)">★ Pareto front</span>`);
          showTooltip(ev, lines.join("<br>"));
        } else {
          hideTooltip();
        }
      },
      onLeave() {
        drawFrame(-1);
        canvas.style.cursor = "default";
      },
      onClick(mx, my) {
        if (!onClick) return;
        const idx = findNearest(mx, my);
        if (idx >= 0) onClick(valid[idx].raw, valid[idx].idx);
      },
    };
  }

  // ------------------------------------------------------------------ 2. HISTOGRAM
  function histogram(canvas, values, opts = {}) {
    if (!canvas) return;
    const t = theme();
    const { ctx, w, h } = prepCanvas(canvas, 250);
    const { xLabel = "", yLabel = "Count", bins = null, color = null } = opts;

    const nums = (values || []).map(Number).filter((v) => Number.isFinite(v));
    if (!nums.length) {
      canvas._mcState = {};
      return drawEmpty(ctx, w, h, "No numeric values for histogram", t);
    }

    const vMin = Math.min(...nums);
    const vMax = Math.max(...nums);
    const nBins = bins && bins > 0 ? Math.round(bins) : Math.max(5, Math.min(24, Math.ceil(Math.log2(nums.length) + 1)));

    const lo = vMin === vMax ? vMin - 0.5 : vMin;
    const hi = vMin === vMax ? vMax + 0.5 : vMax;
    const binW = (hi - lo) / nBins;
    const counts = new Array(nBins).fill(0);
    nums.forEach((v) => {
      let b = Math.floor((v - lo) / binW);
      if (b >= nBins) b = nBins - 1;
      if (b < 0) b = 0;
      counts[b]++;
    });

    const maxCount = Math.max(...counts, 1);
    const xTicks = niceTicks(lo, hi, 5);
    const yTicks = niceTicks(0, maxCount, 4, true);

    const pad = { l: 48, r: 16, t: 16, b: xLabel ? 42 : 28 };
    const pw = Math.max(40, w - pad.l - pad.r);
    const ph = Math.max(40, h - pad.t - pad.b);
    const toX = (v) => pad.l + ((v - xTicks.min) / (xTicks.max - xTicks.min || 1)) * pw;
    const toY = (v) => pad.t + ph - ((v - yTicks.min) / (yTicks.max - yTicks.min || 1)) * ph;

    const bars = counts.map((c, i) => {
      const b0 = lo + i * binW;
      const b1 = b0 + binW;
      const x0 = toX(b0) + 1;
      const x1 = toX(b1) - 1;
      const yTop = toY(c);
      const yBot = toY(0);
      return { i, b0, b1, count: c, x: x0, y: yTop, bw: Math.max(2, x1 - x0), bh: Math.max(0, yBot - yTop) };
    });

    function drawFrame(hoverIdx = -1) {
      ctx.clearRect(0, 0, w, h);
      drawAxes(ctx, pad, pw, ph, xTicks, yTicks, xLabel, yLabel, t);
      bars.forEach((b, i) => {
        if (b.bh <= 0) return;
        ctx.fillStyle = i === hoverIdx ? t.accent2 : (color || t.accent);
        ctx.globalAlpha = i === hoverIdx ? 0.95 : 0.78;
        ctx.beginPath();
        const r = Math.min(3, b.bw / 2, b.bh);
        ctx.moveTo(b.x, b.y + b.bh);
        ctx.lineTo(b.x, b.y + r);
        ctx.quadraticCurveTo(b.x, b.y, b.x + r, b.y);
        ctx.lineTo(b.x + b.bw - r, b.y);
        ctx.quadraticCurveTo(b.x + b.bw, b.y, b.x + b.bw, b.y + r);
        ctx.lineTo(b.x + b.bw, b.y + b.bh);
        ctx.closePath();
        ctx.fill();
        ctx.globalAlpha = 1;
      });
    }

    drawFrame(-1);
    bindHover(canvas);
    canvas._mcState = {
      onMove(mx, my, ev) {
        const idx = bars.findIndex((b) => mx >= b.x && mx <= b.x + b.bw && my >= pad.t && my <= pad.t + ph);
        drawFrame(idx);
        if (idx >= 0) {
          const b = bars[idx];
          const pct = ((b.count / nums.length) * 100).toFixed(1);
          showTooltip(ev, `Range: <b>${fmtTick(b.b0)} – ${fmtTick(b.b1)}</b><br>Count: <b>${b.count}</b> (${pct}%)`);
        } else {
          hideTooltip();
        }
      },
      onLeave() {
        drawFrame(-1);
      },
    };
  }

  // ------------------------------------------------------------------ 3. LINE (E-V, DOS, Parity)
  function line(canvas, series, opts = {}) {
    if (!canvas) return;
    const t = theme();
    const { ctx, w, h } = prepCanvas(canvas, 260);
    const { xLabel = "", yLabel = "", parity = false } = opts;

    const rawList = Array.isArray(series)
      ? (series.length && (series[0]?.data || Array.isArray(series[0])) ? series : [{ name: yLabel || "Series", data: series }])
      : [series];

    const normalized = rawList
      .filter(Boolean)
      .map((s, idx) => {
        const pts = (s.data || [])
          .map((d) => (Array.isArray(d) ? { x: Number(d[0]), y: Number(d[1]) } : { x: Number(d?.x), y: Number(d?.y), label: d?.label }))
          .filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
        return {
          name: s.name || `Series ${idx + 1}`,
          color: s.color || PALETTE[idx % PALETTE.length],
          dashed: !!s.dashed,
          scatterOnly: !!s.scatterOnly,
          points: s.points !== false,
          data: pts,
        };
      })
      .filter((s) => s.data.length > 0);

    if (!normalized.length) {
      canvas._mcState = {};
      return drawEmpty(ctx, w, h, "No series data to plot", t);
    }

    const allPts = normalized.flatMap((s) => s.data.map((p) => ({ ...p, series: s.name, color: s.color })));
    let minX = Math.min(...allPts.map((p) => p.x));
    let maxX = Math.max(...allPts.map((p) => p.x));
    let minY = Math.min(...allPts.map((p) => p.y));
    let maxY = Math.max(...allPts.map((p) => p.y));

    if (parity) {
      const lo = Math.min(minX, minY);
      const hi = Math.max(maxX, maxY);
      minX = minY = lo;
      maxX = maxY = hi;
    }

    const xTicks = niceTicks(minX, maxX, 5);
    const yTicks = niceTicks(minY, maxY, 5);
    if (parity) {
      const lo = Math.min(xTicks.min, yTicks.min);
      const hi = Math.max(xTicks.max, yTicks.max);
      const eq = niceTicks(lo, hi, 5);
      xTicks.min = yTicks.min = eq.min;
      xTicks.max = yTicks.max = eq.max;
      xTicks.ticks = yTicks.ticks = eq.ticks;
    }

    const showLegend = normalized.length > 1 || parity;
    const pad = { l: 56, r: 18, t: showLegend ? 26 : 16, b: xLabel ? 42 : 28 };
    const pw = Math.max(40, w - pad.l - pad.r);
    const ph = Math.max(40, h - pad.t - pad.b);
    const toX = (v) => pad.l + ((v - xTicks.min) / (xTicks.max - xTicks.min || 1)) * pw;
    const toY = (v) => pad.t + ph - ((v - yTicks.min) / (yTicks.max - yTicks.min || 1)) * ph;

    function drawFrame(hoverPt = null) {
      ctx.clearRect(0, 0, w, h);
      drawAxes(ctx, pad, pw, ph, xTicks, yTicks, xLabel, yLabel, t);

      // Legend
      if (showLegend) {
        let lx = pad.l + pw;
        ctx.font = `11px ${t.font}`;
        ctx.textBaseline = "middle";
        if (parity) {
          const lbl = "y = x";
          lx -= ctx.measureText(lbl).width;
          ctx.fillStyle = t.muted;
          ctx.textAlign = "left";
          ctx.fillText(lbl, lx, 12);
          lx -= 16;
          ctx.save();
          ctx.strokeStyle = t.muted;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(lx, 12);
          ctx.lineTo(lx + 12, 12);
          ctx.stroke();
          ctx.restore();
          lx -= 10;
        }
        normalized.slice(0, 4).forEach((s) => {
          lx -= ctx.measureText(s.name).width;
          ctx.fillStyle = t.text;
          ctx.textAlign = "left";
          ctx.fillText(s.name, lx, 12);
          lx -= 15;
          ctx.strokeStyle = s.color;
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.moveTo(lx, 12);
          ctx.lineTo(lx + 11, 12);
          ctx.stroke();
          lx -= 10;
        });
      }

      // Parity y=x diagonal
      if (parity) {
        ctx.save();
        ctx.strokeStyle = t.muted;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(toX(xTicks.min), toY(yTicks.min));
        ctx.lineTo(toX(xTicks.max), toY(yTicks.max));
        ctx.stroke();
        ctx.restore();
      }

      // Series lines & markers
      normalized.forEach((s) => {
        if (!s.scatterOnly && s.data.length > 1) {
          ctx.save();
          ctx.strokeStyle = s.color;
          ctx.lineWidth = 2;
          if (s.dashed) ctx.setLineDash([5, 4]);
          ctx.beginPath();
          s.data.forEach((p, k) => {
            const px = toX(p.x), py = toY(p.y);
            if (k === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          });
          ctx.stroke();
          ctx.restore();
        }
        if (s.points && (s.scatterOnly || s.data.length <= 80)) {
          ctx.fillStyle = s.color;
          s.data.forEach((p) => {
            ctx.beginPath();
            ctx.arc(toX(p.x), toY(p.y), s.scatterOnly ? 4 : 3, 0, Math.PI * 2);
            ctx.fill();
          });
        }
      });

      if (hoverPt) {
        const px = toX(hoverPt.x), py = toY(hoverPt.y);
        ctx.beginPath();
        ctx.arc(px, py, 6, 0, Math.PI * 2);
        ctx.fillStyle = hoverPt.color;
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = t.text;
        ctx.stroke();
      }
    }

    drawFrame(null);
    bindHover(canvas);
    canvas._mcState = {
      onMove(mx, my, ev) {
        let best = null;
        let bestD2 = 18 * 18;
        for (const p of allPts) {
          const dx = toX(p.x) - mx;
          const dy = toY(p.y) - my;
          const d2 = dx * dx + dy * dy;
          if (d2 < bestD2) {
            bestD2 = d2;
            best = p;
          }
        }
        drawFrame(best);
        if (best) {
          const title = best.label ? `<b>${escHtml(best.label)}</b>` : `<b>${escHtml(best.series)}</b>`;
          showTooltip(
            ev,
            `${title}<br>${escHtml(xLabel || "x")}: <b>${fmtTick(best.x)}</b><br>${escHtml(yLabel || "y")}: <b>${fmtTick(best.y)}</b>`
          );
        } else {
          hideTooltip();
        }
      },
      onLeave() {
        drawFrame(null);
      },
    };
  }

  window.MatCharts = { scatter, histogram, line };
})();
