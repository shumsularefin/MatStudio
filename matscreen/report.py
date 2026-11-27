"""Self-contained HTML report written next to results.csv."""
from __future__ import annotations

import html
import json
import time
from pathlib import Path

from .applications import APPLICATIONS


def _e(x):
    return html.escape("" if x is None else str(x))


def write_report(run_dir: Path, cfg: dict, rows: list, status: str):
    apps = cfg.get("applications") or ["classify"]
    app = APPLICATIONS.get(apps[0], {}).get("name", apps[0])
    ok = [r for r in rows if r.get("status") == "ok"]
    n_m = sum(1 for r in ok if r.get("e_class") == "Metal")
    n_s = sum(1 for r in ok if r.get("e_class") == "Semiconductor")
    n_i = sum(1 for r in ok if r.get("e_class") == "Insulator")
    trs = []
    for r in rows:
        cls = r.get("e_class", "error" if r.get("status") == "error" else "")
        warn = "<br>".join(_e(w) for w in r.get("warnings", []))
        if r.get("status") == "error":
            warn = _e(r.get("error"))
        why = "<br>".join(_e(w) for w in (r.get("scores", {}).get(apps[0], {}).get("why") or []))
        trs.append(f"""<tr><td>{_e(r.get('rank'))}</td><td><b>{_e(r.get('name'))}</b><div class=m>{_e(r.get('formula'))}</div></td>
<td class=num>{_e(r.get('score'))}</td><td><span class="pill {cls.lower()}">{_e(cls)}</span></td>
<td class=num>{_e(r.get('gap_eV'))}{' ± ' + _e(r.get('gap_std_eV')) if r.get('gap_std_eV') is not None else ''}</td>
<td>{_e(r.get('family_label'))}</td><td>{_e(r.get('spacegroup'))}</td><td class=num>{_e(r.get('density'))}</td>
<td class=num>{_e(r.get('B_GPa') and round(r['B_GPa'], 1))}</td><td class=num>{_e(r.get('stability_score'))}</td>
<td class=s>{why}</td><td class=s>{warn}</td></tr>""")
    gaps = [r.get("gap_eV", 0) for r in ok if r.get("e_class") != "Metal"]
    hist = _hist_svg(gaps)
    doc = f"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>MatScreen report</title><style>
:root{{--bg:#F5F4EF;--card:#fff;--ink:#1F1E1D;--mut:#6B6A65;--line:rgba(0,0,0,.08);--acc:#D97757}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1F1E1D;--card:#2A2926;--ink:#ECEAE4;--mut:#A3A29C;--line:rgba(255,255,255,.1)}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 -apple-system,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}}
main{{max-width:1300px;margin:0 auto;padding:32px 16px}} h1{{font-weight:650;letter-spacing:-.02em;margin:0 0 4px}}
.m{{color:var(--mut);font-size:12px}} .cards{{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;min-width:140px}}
.card b{{font-size:24px;display:block}} .tbl{{overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:14px}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{position:sticky;top:0;background:var(--card);color:var(--mut);font-weight:600}} .num{{font-variant-numeric:tabular-nums;text-align:right}}
.s{{font-size:11.5px;color:var(--mut);max-width:320px}} .pill{{padding:2px 8px;border-radius:99px;font-size:12px;font-weight:600}}
.metal{{background:#FFE6DC;color:#A6452A}} .semiconductor{{background:#DDF3E4;color:#1D7A3A}} .insulator{{background:#DCEBFF;color:#1F5FBF}} .error{{background:#FFD9D9;color:#B00}}
</style></head><body><main>
<h1>Screening report</h1><div class=m>{_e(cfg.get('run_name'))} · {time.strftime('%Y-%m-%d %H:%M')} · status: {_e(status)} ·
application: {_e(app)} · model tier: {_e(cfg.get('tier'))} ({_e(', '.join(cfg.get('models') or []) or 'composition only')})</div>
<div class=cards><div class=card><b>{len(rows)}</b>materials</div><div class=card><b>{n_m}</b>metals</div>
<div class=card><b>{n_s}</b>semiconductors</div><div class=card><b>{n_i}</b>insulators</div>
<div class=card><b>{len(rows) - len(ok)}</b>errors</div><div class=card style="flex:1">{hist}</div></div>
<div class=tbl><table><thead><tr><th>#</th><th>Material</th><th>Score</th><th>Class</th><th>Gap (eV)</th><th>Family</th>
<th>Space group</th><th>ρ (g/cm³)</th><th>B (GPa)</th><th>Stability</th><th>Why this score</th><th>Warnings</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></div>
<p class=m>Band gaps: composition-only Random Forest trained on experimental gaps (Matbench expt_gap); typical error ±0.4 eV.
Structures/energies: MACE foundation potentials (PBE-level). ML screening ranks candidates; confirm the best ones with DFT.</p>
</main></body></html>"""
    (Path(run_dir) / "report.html").write_text(doc, encoding="utf-8")


def _hist_svg(gaps):
    if not gaps:
        return "<span class=m>no non-metals</span>"
    bins = [0] * 16
    for g in gaps:
        bins[min(15, int(g / 0.5))] += 1
    mx = max(bins) or 1
    bars = "".join(f'<rect x="{i * 16}" y="{60 - 56 * b / mx}" width="13" height="{56 * b / mx}" rx="2" fill="#D97757"/>'
                   for i, b in enumerate(bins))
    return (f'<div class=m>gap distribution (0–8 eV, 0.5 eV bins)</div><svg viewBox="0 0 256 62" width="256" height="62">'
            f'{bars}</svg>')
