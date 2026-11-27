/* MatScreen Studio — Offline 3D crystal viewer (HTML5 Canvas, zero CDN) */
"use strict";

(() => {
  // CPK-inspired element colors (hex)
  const EL_COLORS = {
    H: "#FFFFFF", He: "#D9FFFF", Li: "#CC80FF", Be: "#C2FF00", B: "#FFB5B5",
    C: "#505050", N: "#3050F8", O: "#FF2222", F: "#90E050", Ne: "#B3E3F5",
    Na: "#AB5CF2", Mg: "#8AFF00", Al: "#BFA6A6", Si: "#F0C8A0", P: "#FF8000",
    S: "#E6C620", Cl: "#1FF01F", Ar: "#80D1E3", K: "#8F40D4", Ca: "#3DFF00",
    Sc: "#E6E6E6", Ti: "#BFC2C7", V: "#A6A6AB", Cr: "#8A99C7", Mn: "#9C7AC7",
    Fe: "#E06633", Co: "#F090A0", Ni: "#50D050", Cu: "#C88033", Zn: "#7D80B0",
    Ga: "#C28F8F", Ge: "#668F8F", As: "#BD80E3", Se: "#FFA100", Br: "#A62929",
    Kr: "#5CB8D1", Rb: "#702EB0", Sr: "#00FF00", Y: "#94FFFF", Zr: "#94E0E0",
    Nb: "#73C2C9", Mo: "#54B5B5", Tc: "#3B9E9E", Ru: "#248F8F", Rh: "#0A7D8C",
    Pd: "#006985", Ag: "#C0C0C0", Cd: "#FFD98F", In: "#A67573", Sn: "#668080",
    Sb: "#9E63B5", Te: "#D47A00", I: "#940094", Xe: "#429EB0", Cs: "#57178F",
    Ba: "#00C900", La: "#70D4FF", Ce: "#FFFFC7", Pr: "#D9FFC7", Nd: "#C7FFC7",
    Pm: "#A3FFC7", Sm: "#8FFFC7", Eu: "#61FFC7", Gd: "#45FFC7", Tb: "#30FFC7",
    Dy: "#1FFFC7", Ho: "#00FF9C", Er: "#00E675", Tm: "#00D452", Yb: "#00BF38",
    Lu: "#00AB24", Hf: "#4DC2FF", Ta: "#4DA6FF", W: "#2194D6", Re: "#267DAB",
    Os: "#266696", Ir: "#175487", Pt: "#D0D0E0", Au: "#FFD123", Hg: "#B8B8D0",
    Tl: "#A6544D", Pb: "#575961", Bi: "#9E4FB5", Po: "#AB5C00", At: "#754F45",
    Rn: "#428296", Fr: "#420066", Ra: "#007D00", Ac: "#70ABFA", Th: "#00BAFF",
    Pa: "#00A1FF", U: "#008FFF",
  };

  // Covalent radii in Angstroms (Cordero et al. / standard values)
  const COV_RADII = {
    H: 0.31, He: 0.28, Li: 1.28, Be: 0.96, B: 0.84, C: 0.76, N: 0.71, O: 0.66, F: 0.57, Ne: 0.58,
    Na: 1.66, Mg: 1.41, Al: 1.21, Si: 1.11, P: 1.07, S: 1.05, Cl: 1.02, Ar: 1.06,
    K: 2.03, Ca: 1.76, Sc: 1.70, Ti: 1.60, V: 1.53, Cr: 1.39, Mn: 1.39, Fe: 1.32, Co: 1.26,
    Ni: 1.24, Cu: 1.32, Zn: 1.22, Ga: 1.22, Ge: 1.20, As: 1.19, Se: 1.20, Br: 1.20, Kr: 1.16,
    Rb: 2.20, Sr: 1.95, Y: 1.90, Zr: 1.75, Nb: 1.64, Mo: 1.54, Tc: 1.47, Ru: 1.46, Rh: 1.42,
    Pd: 1.39, Ag: 1.45, Cd: 1.44, In: 1.42, Sn: 1.39, Sb: 1.39, Te: 1.38, I: 1.39, Xe: 1.40,
    Cs: 2.44, Ba: 2.15, La: 2.07, Ce: 2.04, Pr: 2.03, Nd: 2.01, Pm: 1.99, Sm: 1.98, Eu: 1.98,
    Gd: 1.96, Tb: 1.94, Dy: 1.92, Ho: 1.92, Er: 1.89, Tm: 1.90, Yb: 1.87, Lu: 1.87,
    Hf: 1.75, Ta: 1.70, W: 1.62, Re: 1.51, Os: 1.44, Ir: 1.41, Pt: 1.36, Au: 1.36, Hg: 1.32,
    Tl: 1.45, Pb: 1.46, Bi: 1.48, Th: 2.06, Pa: 2.00, U: 1.96,
  };

  function elColor(el) {
    return EL_COLORS[el] || "#9E9E9E";
  }

  function elCovRadius(el) {
    return COV_RADII[el] || 1.45;
  }

  function elDisplayRadius(el) {
    const r = elCovRadius(el);
    return Math.max(0.28, Math.min(0.68, 0.22 + r * 0.2));
  }

  function cleanElement(raw) {
    if (!raw) return "X";
    const m = String(raw).match(/^([A-Z][a-z]?)/);
    return m ? m[1] : String(raw).replace(/[^A-Za-z]/g, "").slice(0, 2) || "X";
  }

  function parseCifNum(s) {
    if (s === undefined || s === null) return NaN;
    const cleaned = String(s).replace(/\([^)]*\)/g, "").trim();
    return parseFloat(cleaned);
  }

  function tokenizeCif(text) {
    const tokens = [];
    const lines = String(text).replace(/\r\n?/g, "\n").split("\n");
    let inSemi = false;
    let semiBuf = [];

    for (let li = 0; li < lines.length; li++) {
      const line = lines[li];
      if (inSemi) {
        if (line.startsWith(";")) {
          tokens.push(semiBuf.join("\n"));
          semiBuf = [];
          inSemi = false;
        } else {
          semiBuf.push(line);
        }
        continue;
      }
      if (line.startsWith(";")) {
        inSemi = true;
        semiBuf = [line.slice(1)];
        continue;
      }
      let i = 0;
      const n = line.length;
      while (i < n) {
        const ch = line[i];
        if (ch === " " || ch === "\t") {
          i++;
          continue;
        }
        if (ch === "#") break;
        if (ch === "'" || ch === '"') {
          const q = ch;
          i++;
          let start = i;
          while (i < n) {
            if (line[i] === q && (i + 1 === n || line[i + 1] === " " || line[i + 1] === "\t")) {
              break;
            }
            i++;
          }
          tokens.push(line.slice(start, i));
          if (i < n && line[i] === q) i++;
        } else {
          const start = i;
          while (i < n && line[i] !== " " && line[i] !== "\t") i++;
          tokens.push(line.slice(start, i));
        }
      }
    }
    return tokens;
  }

  function parseSymOpExpr(expr) {
    const parts = expr.toLowerCase().replace(/\s+/g, "").split(",");
    if (parts.length !== 3) return null;
    return parts.map((p) => {
      let cx = 0, cy = 0, cz = 0, c0 = 0;
      const terms = p.match(/[+-]?[^+-]+/g) || [];
      for (const t of terms) {
        if (t.includes("x")) {
          const coef = t.replace("x", "");
          cx += coef === "" || coef === "+" ? 1 : coef === "-" ? -1 : parseFloat(coef);
        } else if (t.includes("y")) {
          const coef = t.replace("y", "");
          cy += coef === "" || coef === "+" ? 1 : coef === "-" ? -1 : parseFloat(coef);
        } else if (t.includes("z")) {
          const coef = t.replace("z", "");
          cz += coef === "" || coef === "+" ? 1 : coef === "-" ? -1 : parseFloat(coef);
        } else if (t.includes("/")) {
          const [num, den] = t.split("/");
          c0 += parseFloat(num) / parseFloat(den);
        } else {
          c0 += parseFloat(t);
        }
      }
      if ([cx, cy, cz, c0].some(Number.isNaN)) return null;
      return [cx, cy, cz, c0];
    });
  }

  function wrapFrac(v) {
    let w = v - Math.floor(v);
    if (w >= 1 - 1e-6) w -= 1;
    if (w < 0) w += 1;
    return w;
  }

  function parseCIF(text) {
    const tokens = tokenizeCif(text);
    const scalars = {};
    const symops = [];
    const rawAtoms = [];

    let i = 0;
    while (i < tokens.length) {
      const tok = tokens[i];
      const low = tok.toLowerCase();
      if (low === "loop_") {
        i++;
        const cols = [];
        while (i < tokens.length && tokens[i].startsWith("_")) {
          cols.push(tokens[i].toLowerCase());
          i++;
        }
        const rows = [];
        while (
          i < tokens.length &&
          !tokens[i].startsWith("_") &&
          tokens[i].toLowerCase() !== "loop_" &&
          !tokens[i].toLowerCase().startsWith("data_")
        ) {
          if (cols.length === 0) { i++; break; }
          if (i + cols.length > tokens.length) break;
          rows.push(tokens.slice(i, i + cols.length));
          i += cols.length;
        }
        const symIdx = cols.findIndex((c) => c === "_space_group_symop_operation_xyz" || c === "_symmetry_equiv_pos_as_xyz");
        if (symIdx >= 0) {
          for (const row of rows) {
            const parsed = parseSymOpExpr(row[symIdx]);
            if (parsed && !parsed.some((x) => x === null)) symops.push(parsed);
          }
        }
        const fxIdx = cols.indexOf("_atom_site_fract_x");
        const fyIdx = cols.indexOf("_atom_site_fract_y");
        const fzIdx = cols.indexOf("_atom_site_fract_z");
        const cxIdx = cols.indexOf("_atom_site_cartn_x");
        const cyIdx = cols.indexOf("_atom_site_cartn_y");
        const czIdx = cols.indexOf("_atom_site_cartn_z");
        const symElIdx = cols.indexOf("_atom_site_type_symbol");
        const lblIdx = cols.indexOf("_atom_site_label");

        if ((fxIdx >= 0 && fyIdx >= 0 && fzIdx >= 0) || (cxIdx >= 0 && cyIdx >= 0 && czIdx >= 0)) {
          for (const row of rows) {
            const rawSym = symElIdx >= 0 ? row[symElIdx] : (lblIdx >= 0 ? row[lblIdx] : "X");
            const el = cleanElement(rawSym);
            const label = lblIdx >= 0 ? row[lblIdx] : el;
            if (fxIdx >= 0) {
              const fx = parseCifNum(row[fxIdx]);
              const fy = parseCifNum(row[fyIdx]);
              const fz = parseCifNum(row[fzIdx]);
              if (![fx, fy, fz].some(Number.isNaN)) {
                rawAtoms.push({ el, label, fx, fy, fz, isCart: false });
              }
            } else {
              const cx = parseCifNum(row[cxIdx]);
              const cy = parseCifNum(row[cyIdx]);
              const cz = parseCifNum(row[czIdx]);
              if (![cx, cy, cz].some(Number.isNaN)) {
                rawAtoms.push({ el, label, cx, cy, cz, isCart: true });
              }
            }
          }
        }
        continue;
      }
      if (tok.startsWith("_")) {
        if (i + 1 < tokens.length && !tokens[i + 1].startsWith("_") && tokens[i + 1].toLowerCase() !== "loop_") {
          scalars[low] = tokens[i + 1];
          i += 2;
        } else {
          i++;
        }
        continue;
      }
      i++;
    }

    const a = parseCifNum(scalars["_cell_length_a"]) || 10;
    const b = parseCifNum(scalars["_cell_length_b"]) || 10;
    const c = parseCifNum(scalars["_cell_length_c"]) || 10;
    const alpha = parseCifNum(scalars["_cell_angle_alpha"]) || 90;
    const beta = parseCifNum(scalars["_cell_angle_beta"]) || 90;
    const gamma = parseCifNum(scalars["_cell_angle_gamma"]) || 90;

    // Lattice vectors
    const d2r = Math.PI / 180;
    const ca = Math.cos(alpha * d2r);
    const cb = Math.cos(beta * d2r);
    const cg = Math.cos(gamma * d2r);
    const sg = Math.sin(gamma * d2r) || 1e-6;

    const va = [a, 0, 0];
    const vb = [b * cg, b * sg, 0];
    const cx = c * cb;
    const cy = c * (ca - cb * cg) / sg;
    const cz = Math.sqrt(Math.max(0, c * c - cx * cx - cy * cy));
    const vc = [cx, cy, cz];

    // Expand symmetry operations for fractional coordinates
    let atoms = [];
    const fracAtoms = rawAtoms.filter((at) => !at.isCart);
    const cartAtoms = rawAtoms.filter((at) => at.isCart);

    if (fracAtoms.length) {
      const ops = symops.length > 0 ? symops : [[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]];
      for (const at of fracAtoms) {
        for (const op of ops) {
          const fx = wrapFrac(op[0][0] * at.fx + op[0][1] * at.fy + op[0][2] * at.fz + op[0][3]);
          const fy = wrapFrac(op[1][0] * at.fx + op[1][1] * at.fy + op[1][2] * at.fz + op[1][3]);
          const fz = wrapFrac(op[2][0] * at.fx + op[2][1] * at.fy + op[2][2] * at.fz + op[2][3]);
          const dup = atoms.some((e) => {
            const dx = Math.min(Math.abs(e.fx - fx), 1 - Math.abs(e.fx - fx));
            const dy = Math.min(Math.abs(e.fy - fy), 1 - Math.abs(e.fy - fy));
            const dz = Math.min(Math.abs(e.fz - fz), 1 - Math.abs(e.fz - fz));
            return dx < 1e-3 && dy < 1e-3 && dz < 1e-3;
          });
          if (!dup) atoms.push({ el: at.el, label: at.label, fx, fy, fz });
        }
      }
    }

    if (cartAtoms.length && !fracAtoms.length) {
      // Convert Cartesian to fractional using inverse lattice matrix
      const det = va[0] * (vb[1] * vc[2] - vb[2] * vc[1]);
      for (const at of cartAtoms) {
        let fx = 0, fy = 0, fz = 0;
        if (Math.abs(det) > 1e-9) {
          fz = at.cz / vc[2];
          fy = (at.cy - fz * vc[1]) / vb[1];
          fx = (at.cx - fy * vb[0] - fz * vc[0]) / va[0];
        }
        atoms.push({ el: at.el, label: at.label, fx, fy, fz, cart: [at.cx, at.cy, at.cz] });
      }
    }

    return {
      formula: scalars["_chemical_formula_structural"] || scalars["_chemical_formula_sum"] || "",
      cell: { a, b, c, alpha, beta, gamma, va, vb, vc },
      atoms,
    };
  }

  function fracToCart(fx, fy, fz, cell) {
    const { va, vb, vc } = cell;
    return [
      fx * va[0] + fy * vb[0] + fz * vc[0],
      fx * va[1] + fy * vb[1] + fz * vc[1],
      fx * va[2] + fy * vb[2] + fz * vc[2],
    ];
  }

  function buildSupercell(parsed, n) {
    const { cell, atoms } = parsed;
    const scAtoms = [];
    const cx = (n * (cell.va[0] + cell.vb[0] + cell.vc[0])) / 2;
    const cy = (n * (cell.va[1] + cell.vb[1] + cell.vc[1])) / 2;
    const cz = (n * (cell.va[2] + cell.vb[2] + cell.vc[2])) / 2;

    for (let ix = 0; ix < n; ix++) {
      for (let iy = 0; iy < n; iy++) {
        for (let iz = 0; iz < n; iz++) {
          for (const at of atoms) {
            const p = fracToCart(at.fx + ix, at.fy + iy, at.fz + iz, cell);
            scAtoms.push({
              el: at.el,
              label: at.label,
              fx: at.fx + ix,
              fy: at.fy + iy,
              fz: at.fz + iz,
              x: p[0] - cx,
              y: p[1] - cy,
              z: p[2] - cz,
              rCov: elCovRadius(at.el),
              rDisp: elDisplayRadius(at.el),
              color: elColor(at.el),
            });
          }
        }
      }
    }

    // Detect bonds
    const bonds = [];
    const maxN = scAtoms.length;
    for (let i = 0; i < maxN; i++) {
      const a1 = scAtoms[i];
      for (let j = i + 1; j < maxN; j++) {
        const a2 = scAtoms[j];
        const dx = a2.x - a1.x;
        const dy = a2.y - a1.y;
        const dz = a2.z - a1.z;
        const maxD = 1.25 * (a1.rCov + a2.rCov);
        if (Math.abs(dx) > maxD || Math.abs(dy) > maxD || Math.abs(dz) > maxD) continue;
        const d2 = dx * dx + dy * dy + dz * dz;
        if (d2 > 0.16 && d2 <= maxD * maxD) {
          bonds.push([i, j]);
        }
      }
    }

    // Unit cell wireframe vertices (always 1x1x1 primary cell, centered relative to supercell center)
    const corners = [
      [0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0],
      [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1],
    ].map(([u, v, w]) => {
      const p = fracToCart(u, v, w, cell);
      return [p[0] - cx, p[1] - cy, p[2] - cz];
    });

    const edges = [
      [0, 1], [0, 2], [0, 4],
      [1, 3], [1, 5], [2, 3], [2, 6],
      [3, 7], [4, 5], [4, 6], [5, 7], [6, 7],
    ];

    // Bounding radius
    let maxR = 1;
    for (const p of corners) {
      maxR = Math.max(maxR, Math.hypot(p[0], p[1], p[2]));
    }
    for (const at of scAtoms) {
      maxR = Math.max(maxR, Math.hypot(at.x, at.y, at.z) + at.rDisp);
    }

    return { atoms: scAtoms, bonds, corners, edges, radius: maxR };
  }

  // 3x3 rotation matrix helpers
  function mulMat3(A, B) {
    const C = new Float64Array(9);
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 3; c++) {
        C[r * 3 + c] =
          A[r * 3 + 0] * B[0 * 3 + c] +
          A[r * 3 + 1] * B[1 * 3 + c] +
          A[r * 3 + 2] * B[2 * 3 + c];
      }
    }
    return C;
  }

  function rotX(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return new Float64Array([1, 0, 0, 0, c, -s, 0, s, c]);
  }

  function rotY(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return new Float64Array([c, 0, s, 0, 1, 0, -s, 0, c]);
  }

  function defaultRotMatrix() {
    return mulMat3(rotX(-0.32), rotY(0.52));
  }

  function shadeHex(hex, factor) {
    const h = hex.replace("#", "");
    if (h.length !== 6) return hex;
    const r = Math.max(0, Math.min(255, Math.round(parseInt(h.slice(0, 2), 16) * factor)));
    const g = Math.max(0, Math.min(255, Math.round(parseInt(h.slice(2, 4), 16) * factor)));
    const b = Math.max(0, Math.min(255, Math.round(parseInt(h.slice(4, 6), 16) * factor)));
    return `rgb(${r},${g},${b})`;
  }

  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  function downloadCif(text, filename) {
    const blob = new Blob([text], { type: "chemical/x-cif;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "structure.cif";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function isLikelyUrl(str) {
    if (!str || typeof str !== "string") return false;
    const t = str.trim();
    if (t.includes("\n") || /^data_/im.test(t)) return false;
    return /^(https?:\/\/|\/|blob:)/i.test(t) || /\.cif(\?.*)?$/i.test(t);
  }

  function mount(container, cifTextOrUrl, opts = {}) {
    const el = typeof container === "string" ? document.querySelector(container) : container;
    if (!el) return null;

    let destroyed = false;
    let cifText = "";
    let parsed = null;
    let scene = null;
    let supercell = opts.supercell === 2 ? 2 : 1;
    let showBonds = opts.showBonds !== false;
    let showCell = opts.showCell !== false;
    let rot = defaultRotMatrix();
    let zoom = 1.0;
    let hoverAtom = null;
    let projectedAtoms = [];

    const height = opts.height || 260;
    const filename = opts.filename || "structure.cif";

    el.innerHTML = `
      <div class="mv3d-wrap" style="border:1px solid var(--line);border-radius:12px;background:var(--card-2);overflow:hidden">
        <div class="mv3d-bar" style="display:flex;align-items:center;gap:6px;padding:7px 10px;border-bottom:1px solid var(--line);flex-wrap:wrap">
          <div class="seg" data-mv-sc>
            <button type="button" data-sc="1" class="${supercell === 1 ? "on" : ""}">1×1×1</button>
            <button type="button" data-sc="2" class="${supercell === 2 ? "on" : ""}">2×2×2</button>
          </div>
          <button type="button" class="btn sm ${showBonds ? "primary" : ""}" data-mv-bonds>Bonds</button>
          <button type="button" class="btn sm ${showCell ? "primary" : ""}" data-mv-cell>Cell</button>
          <button type="button" class="btn sm" data-mv-reset title="Reset view">Reset</button>
          <span class="grow"></span>
          <button type="button" class="btn sm" data-mv-dl disabled>Download CIF</button>
        </div>
        <div style="position:relative;height:${height}px">
          <canvas style="width:100%;height:100%;display:block;cursor:grab"></canvas>
          <div data-mv-msg style="position:absolute;inset:0;display:grid;place-items:center;padding:14px;text-align:center;color:var(--muted);font-size:12.5px">Loading structure…</div>
        </div>
        <div data-mv-info style="padding:5px 10px;border-top:1px solid var(--line);font-size:11.5px;color:var(--muted);display:flex;justify-content:space-between;gap:8px;min-height:24px">
          <span data-mv-meta>Drag to rotate · Scroll to zoom</span>
          <span class="mono" data-mv-hover></span>
        </div>
      </div>
    `;

    const canvas = el.querySelector("canvas");
    const msgEl = el.querySelector("[data-mv-msg]");
    const metaEl = el.querySelector("[data-mv-meta]");
    const hoverEl = el.querySelector("[data-mv-hover]");
    const dlBtn = el.querySelector("[data-mv-dl]");
    const bondsBtn = el.querySelector("[data-mv-bonds]");
    const cellBtn = el.querySelector("[data-mv-cell]");
    const resetBtn = el.querySelector("[data-mv-reset]");
    const scBtns = el.querySelectorAll("[data-mv-sc] button");

    function setMsg(text) {
      if (!msgEl) return;
      msgEl.textContent = text || "";
      msgEl.style.display = text ? "grid" : "none";
    }

    function rebuildScene() {
      if (!parsed || !parsed.atoms.length) return;
      scene = buildSupercell(parsed, supercell);
      const { a, b, c } = parsed.cell;
      metaEl.textContent = `${scene.atoms.length} atoms · a=${a.toFixed(2)}, b=${b.toFixed(2)}, c=${c.toFixed(2)} Å`;
      render();
    }

    function transformPt(x, y, z) {
      return [
        rot[0] * x + rot[1] * y + rot[2] * z,
        rot[3] * x + rot[4] * y + rot[5] * z,
        rot[6] * x + rot[7] * y + rot[8] * z,
      ];
    }

    function render() {
      if (destroyed || !canvas || !scene) return;
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      if (w <= 0 || h <= 0) return;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const camDist = scene.radius * 3.6;
      const focal = Math.min(w, h) * 1.35 * zoom;
      const cx = w / 2;
      const cy = h / 2;

      const project = (pt) => {
        const [rx, ry, rz] = transformPt(pt[0], pt[1], pt[2]);
        const denom = Math.max(0.5, camDist - rz);
        const s = focal / denom;
        return { sx: cx + rx * s, sy: cy - ry * s, z: rz, s };
      };

      // Unit cell wireframe
      if (showCell) {
        const pc = scene.corners.map(project);
        ctx.save();
        ctx.strokeStyle = cssVar("--muted", "#888");
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1.1;
        for (const [i, j] of scene.edges) {
          ctx.beginPath();
          ctx.moveTo(pc[i].sx, pc[i].sy);
          ctx.lineTo(pc[j].sx, pc[j].sy);
          ctx.stroke();
        }
        // Highlight a, b, c axes from origin (corner 0)
        const axes = [
          [1, "#E5483D", "a"],
          [2, "#2FA84F", "b"],
          [4, "#0A7AFF", "c"],
        ];
        ctx.globalAlpha = 0.85;
        ctx.lineWidth = 1.8;
        ctx.font = "600 11px sans-serif";
        for (const [idx, col, lbl] of axes) {
          ctx.strokeStyle = col;
          ctx.fillStyle = col;
          ctx.beginPath();
          ctx.moveTo(pc[0].sx, pc[0].sy);
          ctx.lineTo(pc[idx].sx, pc[idx].sy);
          ctx.stroke();
          ctx.fillText(lbl, pc[idx].sx + 4, pc[idx].sy - 3);
        }
        ctx.restore();
      }

      // Project atoms
      const proj = scene.atoms.map((at, idx) => {
        const p = project([at.x, at.y, at.z]);
        return { idx, at, sx: p.sx, sy: p.sy, z: p.z, r: Math.max(2.5, at.rDisp * p.s) };
      });
      projectedAtoms = proj;

      // Build drawables (atoms + bonds) for painter's sort
      const items = [];
      for (const p of proj) {
        items.push({ kind: "atom", z: p.z, p });
      }
      if (showBonds) {
        for (const [i, j] of scene.bonds) {
          const p1 = proj[i];
          const p2 = proj[j];
          items.push({ kind: "bond", z: (p1.z + p2.z) * 0.5 - 0.05, p1, p2 });
        }
      }
      items.sort((a, b) => a.z - b.z);

      const bondCol = cssVar("--line-2", "rgba(128,128,128,0.45)");
      const rimCol = cssVar("--ink", "#222");

      for (const it of items) {
        if (it.kind === "bond") {
          const { p1, p2 } = it;
          const mx = (p1.sx + p2.sx) * 0.5;
          const my = (p1.sy + p2.sy) * 0.5;
          const lw = Math.max(1.5, Math.min(6, (p1.r + p2.r) * 0.16));
          ctx.lineCap = "round";
          ctx.lineWidth = lw;
          ctx.strokeStyle = shadeHex(p1.at.color, 0.85);
          ctx.beginPath();
          ctx.moveTo(p1.sx, p1.sy);
          ctx.lineTo(mx, my);
          ctx.stroke();
          ctx.strokeStyle = shadeHex(p2.at.color, 0.85);
          ctx.beginPath();
          ctx.moveTo(mx, my);
          ctx.lineTo(p2.sx, p2.sy);
          ctx.stroke();
          ctx.strokeStyle = bondCol;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        } else {
          const { p } = it;
          const { sx, sy, r, at } = p;
          const grad = ctx.createRadialGradient(sx - r * 0.32, sy - r * 0.32, r * 0.08, sx, sy, r);
          grad.addColorStop(0, "#FFFFFF");
          grad.addColorStop(0.28, at.color);
          grad.addColorStop(1, shadeHex(at.color, 0.52));
          ctx.beginPath();
          ctx.arc(sx, sy, r, 0, Math.PI * 2);
          ctx.fillStyle = grad;
          ctx.fill();
          ctx.lineWidth = hoverAtom === p.idx ? 2 : 0.8;
          ctx.strokeStyle = hoverAtom === p.idx ? cssVar("--accent", "#D97757") : rimCol;
          ctx.globalAlpha = hoverAtom === p.idx ? 1 : 0.45;
          ctx.stroke();
          ctx.globalAlpha = 1;
        }
      }
    }

    // Mouse interaction
    let dragging = false;
    let lastX = 0, lastY = 0;

    canvas.addEventListener("mousedown", (e) => {
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      canvas.style.cursor = "grabbing";
    });

    const onMouseMove = (e) => {
      if (destroyed) return;
      if (dragging) {
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        rot = mulMat3(rotY(dx * 0.01), mulMat3(rotX(dy * 0.01), rot));
        render();
        return;
      }
      if (e.target === canvas && projectedAtoms.length) {
        const rect = canvas.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        let hit = null;
        let bestZ = -Infinity;
        for (const p of projectedAtoms) {
          const d = Math.hypot(mx - p.sx, my - p.sy);
          if (d <= p.r && p.z > bestZ) {
            bestZ = p.z;
            hit = p;
          }
        }
        const newHover = hit ? hit.idx : null;
        if (newHover !== hoverAtom) {
          hoverAtom = newHover;
          hoverEl.textContent = hit
            ? `${hit.at.label} (${hit.at.el}) [${hit.at.fx.toFixed(2)}, ${hit.at.fy.toFixed(2)}, ${hit.at.fz.toFixed(2)}]`
            : "";
          render();
        }
      }
    };

    const onMouseUp = () => {
      if (!dragging) return;
      dragging = false;
      canvas.style.cursor = "grab";
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);

    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.1 : 0.91;
      zoom = Math.max(0.25, Math.min(5.0, zoom * factor));
      render();
    }, { passive: false });

    canvas.addEventListener("dblclick", () => {
      rot = defaultRotMatrix();
      zoom = 1.0;
      render();
    });

    // Toolbar events
    scBtns.forEach((b) => {
      b.onclick = () => {
        supercell = Number(b.dataset.sc);
        scBtns.forEach((x) => x.classList.toggle("on", Number(x.dataset.sc) === supercell));
        rebuildScene();
      };
    });

    bondsBtn.onclick = () => {
      showBonds = !showBonds;
      bondsBtn.classList.toggle("primary", showBonds);
      render();
    };

    cellBtn.onclick = () => {
      showCell = !showCell;
      cellBtn.classList.toggle("primary", showCell);
      render();
    };

    resetBtn.onclick = () => {
      rot = defaultRotMatrix();
      zoom = 1.0;
      render();
    };

    dlBtn.onclick = () => {
      if (cifText) downloadCif(cifText, filename);
    };

    let ro = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => render());
      ro.observe(canvas);
    }

    async function load(src) {
      if (!src) {
        setMsg("No CIF structure available.");
        return;
      }
      setMsg("Loading structure…");
      try {
        let text = src;
        if (isLikelyUrl(src)) {
          const resp = await fetch(src);
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          text = await resp.text();
        }
        if (destroyed) return;
        cifText = text;
        parsed = parseCIF(text);
        if (!parsed.atoms.length) {
          setMsg("Could not parse atoms from CIF.");
          dlBtn.disabled = !cifText;
          return;
        }
        setMsg("");
        dlBtn.disabled = false;
        rebuildScene();
      } catch (err) {
        if (!destroyed) setMsg(`Preview unavailable (${err.message})`);
      }
    }

    load(cifTextOrUrl);

    return {
      setCif: load,
      resetView: () => { rot = defaultRotMatrix(); zoom = 1.0; render(); },
      destroy: () => {
        destroyed = true;
        window.removeEventListener("mousemove", onMouseMove);
        window.removeEventListener("mouseup", onMouseUp);
        if (ro) ro.disconnect();
      },
    };
  }

  window.MatViewer3D = { mount, parseCIF };
})();
