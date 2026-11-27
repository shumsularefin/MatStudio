window.GUIDE_HTML = `
<div class="head"><div><h1>Guide</h1><div class="sub">Everything you need to use MatScreen Studio, in plain words.</div></div></div>

<div class="flow"><span>Thousands of ideas</span><i>→</i><span>Lite (seconds)</span><i>→</i><span>Small / Medium (minutes)</span><i>→</i><span>Heavy / Ensemble (hours)</span><i>→</i><span>Few candidates</span><i>→</i><span>VASP / DFT</span></div>

<h2>What the program does</h2>
<p>It takes crystal structures or chemical formulas, predicts their properties with machine-learning (ML) models, and ranks them for an application you choose, such as solar cells or catalysts.
It never replaces DFT. It tells you <b>which</b> DFT calculations are worth running. Numbers are good for <b>trends and ranking</b>, not for publication.</p>

<h2>Quick start (2 minutes)</h2>
<ol>
<li>Go to <b>New Screening</b> and click <i>load the example structures</i> in the welcome box.</li>
<li>Step 3: pick an application, for example <i>Solar-cell absorber</i>.</li>
<li>Step 4: pick <b>Small</b>.</li>
<li>Click <b>Start screening</b>. The <b>Live Monitor</b> shows progress, time left, CPU use and the log.</li>
<li>When it finishes, <b>Results</b> opens the ranked table. Click any row for every detail and the reasons behind its score.</li>
</ol>

<h2>The three kinds of input</h2>
<table><tr><th>Input</th><th>When to use it</th><th>What you get</th></tr>
<tr><td><b>Structure files</b></td><td>You have CIF files (Materials Project, COD, ICSD, VESTA) or VASP POSCAR / CONTCAR / vasprun.xml. Any structure: perovskite, scheelite, spinel, 2D monolayer, heterostructure, alloy…</td><td>Everything, including ML-relaxed structures, lattice, density, bulk modulus and stability.</td></tr>
<tr><td><b>Formula list</b></td><td>You only have compositions (a CSV with a <code>formula</code> column, or pasted text).</td><td>Band gap, metal / semiconductor / insulator, descriptors and scores. ABX3 perovskites can also be built in 3D and relaxed.</td></tr>
<tr><td><b>Generator</b></td><td>You want to explore a whole chemical family, e.g. <code>{A}{B}O3</code> with A = lanthanides and B = 3d metals.</td><td>A combinatorial library (charge-balanced only, if you want), screened like a formula list.</td></tr></table>

<h2>Electronic classes</h2>
<table><tr><th>Class</th><th>Rule (adjustable in step 3 → thresholds)</th><th>Meaning</th></tr>
<tr><td><span class="pill metal">Metal</span></td><td>P(metal) ≥ 0.5 or gap &lt; 0.1 eV</td><td>Conducts electricity like a metal (conductor).</td></tr>
<tr><td><span class="pill semiconductor">Semiconductor</span></td><td>0.1 eV ≤ gap ≤ 4 eV</td><td>Solar cells, LEDs, photocatalysts, transistors.</td></tr>
<tr><td><span class="pill insulator">Insulator</span></td><td>gap &gt; 4 eV</td><td>Dielectrics, transparent substrates.</td></tr></table>
<p>Calls with P(metal) between 0.35 and 0.65 are marked <b>uncertain</b> (a “?” in the table). Gaps are reported as value ± spread across the forest's 300 trees.</p>

<h2>Calculation levels (models)</h2>
<table><tr><th>Level</th><th>What runs</th><th>Speed</th></tr>
<tr><td><b>Lite</b></td><td>Random-Forest composition model trained on 4,604 <i>experimental</i> band gaps (92–93 % metal/non-metal accuracy, ±0.43 eV gap error in cross-validation). Plus physics descriptors.</td><td>~0.05 s per material</td></tr>
<tr><td><b>Small</b></td><td>Lite + structure relaxation with MACE-MP-0 <i>small</i>, a neural-network interatomic potential trained on 1.6 M DFT calculations.</td><td>seconds per structure</td></tr>
<tr><td><b>Medium</b></td><td>Lite + MACE-MP-0 medium, tighter relaxation, bulk modulus.</td><td>~1 min</td></tr>
<tr><td><b>Heavy</b></td><td>Lite + MACE-MPA-0 (12 M training structures), very tight relaxation, relaxed-ion E–V curve, symmetry-breaking (shake) test.</td><td>several min</td></tr>
<tr><td><b>Ensemble</b></td><td>Three independent MACE models + molecular dynamics. If the models disagree, the result is flagged.</td><td>10–20 min</td></tr></table>
<p>Times are for a ~20–40-atom cell on a 12-thread CPU. A CUDA GPU (Advanced → Device) is 5–20× faster.</p>

<h2>Advanced parameters explained</h2>
<table>
<tr><td><b>f<sub>max</sub></b></td><td>Relaxation stops when the largest force on any atom is below this (eV/Å). Smaller is more accurate and slower. VASP's EDIFFG = −0.01 is the same as 0.01.</td></tr>
<tr><td><b>Max steps</b></td><td>Safety limit for the optimiser. If it is reached, the row gets a “not converged” warning.</td></tr>
<tr><td><b>Optimiser</b></td><td>BFGS is a good default. FIRE is more robust for bad starting structures. LBFGS uses less memory for big cells.</td></tr>
<tr><td><b>Keep symmetry</b></td><td>Keeps the starting space group, like VASP ISYM. Turn it off to let the structure find lower symmetry.</td></tr>
<tr><td><b>Relax cell</b></td><td>Also optimises lattice parameters, like VASP ISIF = 3.</td></tr>
<tr><td><b>2D mode</b></td><td>For slabs and monolayers: the out-of-plane cell vector (vacuum) is never relaxed.</td></tr>
<tr><td><b>Bulk modulus</b></td><td>Energy at several volumes fitted with a Birch–Murnaghan equation of state. Stiffness in GPa.</td></tr>
<tr><td><b>Shake test</b></td><td>Atoms are displaced randomly by 0.03 Å and relaxed without symmetry. If the energy drops by more than 1 meV/atom, the structure is not a true minimum.</td></tr>
<tr><td><b>MD</b></td><td>Short molecular dynamics at the chosen temperature. Large atomic displacements suggest the structure is unstable at that temperature.</td></tr>
<tr><td><b>Precision</b></td><td>float64 for relaxations (recommended). float32 is about twice as fast for quick looks.</td></tr>
<tr><td><b>Threads</b></td><td>How many CPU cores the engine uses. Leave a few free if you want to keep working on the PC.</td></tr></table>

<h2>How scores work</h2>
<p>Each application combines simple, visible criteria into a 0–100 score: the gap window, band-edge positions, conductivity, required elements, and so on. The score is then multiplied by a stability factor (weight adjustable) and by penalties for toxic or rare elements.
Click a result to see <b>exactly why</b> it got its score. Criteria marked <i>heuristic</i> (OER/HER catalysts, battery, ferroelectric, thermoelectric, magnetic) are rule-of-thumb pre-filters, not property predictions.</p>
<ul>
<li><b>Band edges</b> use the Butler–Ginley method: E<sub>CB</sub> = −χ + E<sub>g</sub>/2 vs vacuum, with χ the geometric-mean Mulliken electronegativity. Water splitting needs CB above −4.44 eV and VB below −5.67 eV.</li>
<li><b>SQ limit</b>: Shockley–Queisser detailed-balance efficiency (blackbody sun at 5778 K). The maximum is ≈ 30 % at 1.34 eV.</li>
<li><b>Perovskite stability</b>: Goldschmidt t (0.8–1.0 typical), octahedral factor μ (&gt; 0.41) and Bartel τ (&lt; 4.18 means perovskite, 92 % accurate).</li></ul>

<h2>Output files</h2>
<table><tr><td><code>results.csv</code></td><td>One row per material, all numbers. Opens in Excel / Origin.</td></tr>
<tr><td><code>results.json</code></td><td>Everything, including per-model results and reasons.</td></tr>
<tr><td><code>report.html</code></td><td>Formatted summary to share.</td></tr>
<tr><td><code>structures/*.cif</code></td><td>ML-relaxed structures (open in VESTA).</td></tr>
<tr><td><code>vasp_candidates/</code></td><td>POSCARs of the top N materials, ready as VASP starting points.</td></tr>
<tr><td><code>run.log</code> / <code>errors.log</code></td><td>Everything that happened, and full technical traces of problems.</td></tr></table>

<h2>Honest limitations</h2>
<ul>
<li>The Lite gap model is composition-only: it cannot tell polymorphs apart, and it is weakest for open-shell 4f / 5f compounds and correlated oxides (for example, the Mott gap of NiO).</li>
<li>MACE potentials are trained on PBE(+U) data. They inherit PBE's tendencies, such as volumes ~1–3 % too large, and they predict no electronic structure.</li>
<li>Absolute energies of different MACE models are not comparable with each other; compare structures, volumes and B instead.</li>
<li>Disordered CIFs (partial occupancies) must be ordered first, for example with VESTA or pymatgen.</li>
<li>Always confirm the shortlist with DFT (VASP: relax → SCF → HSE06 or PBE+U band gap).</li></ul>

<h2>Train your own model (Model Lab)</h2>
<p>Have a table of compositions and any measured or computed property? Load it in Model Lab, choose an algorithm, and train. The app reports honest cross-validated errors and a parity plot. Saved models can be ticked in step 4 → Advanced, and they then add a column to every screening.</p>

<h2>Keyboard</h2>
<p><span class="kbd">Ctrl</span>+<span class="kbd">Enter</span> start screening · <span class="kbd">Esc</span> close detail panel</p>

<h2>References</h2>
<p class="hint">MACE-MP-0: Batatia et al., arXiv:2401.00096 (2023). Matbench: Dunn et al., npj Comput. Mater. 6, 138 (2020). Experimental gaps: Zhuo et al., J. Phys. Chem. Lett. 9, 1668 (2018). Bartel τ: Bartel et al., Sci. Adv. 5, eaav0693 (2019). Band edges: Butler &amp; Ginley, J. Electrochem. Soc. 125, 228 (1978). Shockley &amp; Queisser, J. Appl. Phys. 32, 510 (1961). Dimensionality: Larsen et al., Phys. Rev. Mater. 3, 034003 (2019).</p>
`;
