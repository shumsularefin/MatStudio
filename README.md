# MatScreen Studio

A desktop app for **machine-learning screening of inorganic crystals**: perovskites, double perovskites, scheelites, spinels, Ruddlesden–Popper phases, garnets, 2D materials, heterostructures, or anything else in a CIF / POSCAR.
It runs fully offline on your PC.

## Start it

| How | What to do |
|---|---|
| **The .exe** | Double-click `dist\MatScreen Studio\MatScreen Studio.exe`. To share it, copy the whole `dist\MatScreen Studio` folder. |
| From source | Double-click `MatScreen Studio.pyw`, or run `%USERPROFILE%\mlip-env\Scripts\python.exe -m matscreen.app` |
| In a browser | Add `--browser` to either of the above. |

On this PC everything is already set up: the exe finds the ML engine in `%USERPROFILE%\mlip-env` automatically.

### On a new PC
1. Install Python 3.10–3.13 from python.org.
2. Run `setup_engine.ps1` once (in `dist\MatScreen Studio\_internal\engine_src\` or in this folder):
   `powershell -ExecutionPolicy Bypass -File setup_engine.ps1` (add `-Cuda` for an NVIDIA GPU).
3. Start the exe. **Engine & Settings → Check engine** shows what is installed and can install anything missing.

## What it does

1. **Input**: a folder of structure files, a list of formulas (CSV / XLSX / pasted), or a **generator** such as `{A}{B}O3` with element lists.
2. **Material class**: auto-detected (stoichiometry + dimensionality; monolayers and heterostructures are recognised), or forced.
3. **Application**: solar absorber, tandem top cell, water-splitting or CO₂-reduction photocatalyst, OER/HER electrocatalyst, transparent conductor, LED, IR detector, thermoelectric, dielectric, battery cathode, ferroelectric, magnetic, or a custom rule. Every parameter is a slider.
4. **Model level**: Lite → Small → Medium → Heavy → Ensemble (see the in-app Guide and Models pages).
5. **Output**: `results.csv`, `results.json`, `report.html`, relaxed `structures/*.cif`, `vasp_candidates/*/POSCAR`, `run.log`, `errors.log`.

While a run is going, the **Live Monitor** shows % complete, time remaining, elapsed time, system and engine CPU, per-core load, RAM, a live force-convergence plot, and a terminal-style log. You can pause, resume or cancel. Problems with single materials go to the **Error Log** with full tracebacks; they never stop the run.

**Model Lab** trains your own composition → property model (Random Forest, Extra Trees, Gradient Boosting, kNN, Ridge/Logistic, MLP) from any CSV, with cross-validated errors and a parity plot. Saved models can be applied in screenings.

## Models

* **Lite**: Random Forest on 102 composition features, trained on 4,604 experimental band gaps (Matbench `expt_gap`). 5-fold CV: 92.9 % metal/non-metal accuracy, 0.43 eV gap MAE.
* **MACE foundation potentials**: MP-0 small / medium, MPA-0 medium, OMAT-0 medium (and MP-0 large on demand). They give relaxed structures, energies, bulk modulus and stability tests at roughly PBE quality. They do **not** give band gaps.

Use ML to decide *which* DFT calculations to run, not as final numbers.

## Folder layout

```
matscreen/            the program (engine + GUI server)
  web/                the interface (HTML/CSS/JS, no internet needed)
  data/               element table + Matbench gap dataset
examples/             example structures (NdCuO3, SrTiO3, CaWO4, Si, Cu, MoS2, MoS2/WS2) + formulas.csv
dist/MatScreen Studio the built .exe
build_exe.py          rebuild the exe:  %USERPROFILE%\mlip-env\Scripts\python.exe build_exe.py
setup_engine.ps1      engine installer for a new PC
```

Settings, the trained Lite model and Model-Lab models are stored in `%USERPROFILE%\.matscreen\`.
