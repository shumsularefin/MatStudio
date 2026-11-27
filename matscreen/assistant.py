"""Plain-language assistant for MatScreen Studio.

Provides:
- ``nl_to_config(prompt, api_key="")``: converts a natural-language screening
  request into a valid MatScreen ``config`` dict (100% offline deterministic
  rule parser, with optional LLM refinement when an API key is supplied).
- ``explain_candidate(row, app_id="solar")``: plain-language multi-sentence
  explanation of a screened candidate for a materials-science student.
- ``summarize_run(results, cfg)``: concise plain-language summary of top
  candidates and warnings for a completed screening run.
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Any

from .applications import APPLICATIONS, GLOBAL_PARAMS
from .catalog import FAMILIES, TIERS

# Ordered from most specific to most general so multi-word phrases win.
_APP_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("photocatalyst_h2", (
        "water splitting", "water-splitting", "photocatalyst", "photocatalytic",
        "h2 production", "solar hydrogen", "h+/h2",
    )),
    ("co2_reduction", ("co2 reduction", "co2", "carbon dioxide")),
    ("electrocatalyst_oer", ("oer", "oxygen evolution", "electrocatalyst oer")),
    ("electrocatalyst_her", ("her", "hydrogen evolution", "electrocatalyst her")),
    ("tandem", ("tandem", "top cell", "perovskite-on-silicon", "wide-gap pv")),
    ("solar", ("solar", "photovoltaic", "pv ", " pv", "absorber", "shockley")),
    ("tco", ("transparent conductor", "transparent conducting", "tco")),
    ("led", ("led", "light emitting", "light-emitting", "emitter", "phosphor")),
    ("ir_detector", ("ir detector", "ir photodetector", "infrared", "photodetector", "narrow-gap")),
    ("thermoelectric", ("thermoelectric", "seebeck", "zt", "waste heat")),
    ("dielectric", ("dielectric", "gate insulator", "capacitor", "high-k")),
    ("battery_cathode", ("battery", "cathode", "li-ion", "na-ion", "intercalation")),
    ("ferroelectric", ("ferroelectric", "piezoelectric", "piezo")),
    ("magnetic", ("magnetic", "spintronic", "ferromagnet", "antiferromagnet", "ferrimagnet")),
    ("classify", ("classify", "classification", "electronic class", "band gap only")),
]

# Ordered from most specific to most general.
_FAMILY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("double_perovskite", ("double perovskite", "double-perovskite", "a2bb'x6", "a2bbx6")),
    ("ruddlesden_popper", ("ruddlesden-popper", "ruddlesden popper", "layered perovskite")),
    ("perovskite", ("perovskite", "abx3", "abo3")),
    ("scheelite", ("scheelite", "wolframite", "abo4")),
    ("spinel", ("spinel", "ab2x4", "ab2o4")),
    ("garnet", ("garnet", "a3b2c3o12")),
    ("rocksalt", ("rocksalt", "rock-salt", "zinc-blende", "zincblende", "halite")),
    ("heterostructure", ("heterostructure", "interface", "superlattice", "bilayer")),
    ("2d", ("2d", "monolayer", "nanosheet", "two-dimensional")),
    ("layered", ("layered", "exfoliable", "van der waals", "vdw")),
]

_TIER_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("ensemble", ("ensemble", "heaviest", "molecular dynamics", "md ", "uncertainty", "multi-model")),
    ("heavy", ("heavy", "phonons", "phonon", "elastic", "rattle", "thorough", "tightest", "high accuracy")),
    ("medium", ("medium", "bulk modulus", "eos", "standard")),
    ("small", ("small", "fast relax", "quick relax", "light relax")),
    ("lite", ("lite", "composition-only", "composition only", "no structure", "seconds", "quickest", "fastest")),
]

_ANION_HINTS: dict[str, tuple[str, ...]] = {
    "O": ("oxide", "oxides"),
    "S": ("sulfide", "sulfides", "chalcogenide"),
    "Se": ("selenide", "selenides"),
    "Te": ("telluride", "tellurides"),
    "N": ("nitride", "nitrides", "oxynitride"),
    "F": ("fluoride", "fluorides"),
    "Cl": ("chloride", "chlorides"),
    "Br": ("bromide", "bromides"),
    "I": ("iodide", "iodides", "halide", "halides"),
}


def _match_apps(text: str) -> list[str]:
    found: list[str] = []
    padded = f" {text} "
    for app_id, kws in _APP_KEYWORDS:
        if any(kw in padded for kw in kws):
            if app_id not in found:
                found.append(app_id)
    if not found and ("custom" in text or re.search(r"gap\s*(?:between|from|of)?\s*\d", text)):
        found.append("custom")
    return found or ["classify"]


def _match_family(text: str) -> str:
    padded = f" {text} "
    for fam_id, kws in _FAMILY_KEYWORDS:
        if any(kw in padded for kw in kws):
            return fam_id
    return "auto"


def _match_tier(text: str) -> str:
    padded = f" {text} "
    for tier_id, kws in _TIER_KEYWORDS:
        if any(kw in padded for kw in kws):
            return tier_id
    if any(w in padded for w in ("relax", "structure", "mlip", "mace")):
        return "small"
    return "lite"


def _extract_gap_window(text: str) -> tuple[float | None, float | None]:
    m = re.search(
        r"(?:band\s*gap|gap)\s*(?:between|from|of|in)?\s*(\d+(?:\.\d+)?)\s*(?:-|to|and)\s*(\d+(?:\.\d+)?)\s*(?:ev)?",
        text,
    )
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return (min(lo, hi), max(lo, hi))
    return None, None


def _default_global_params(text: str) -> dict[str, Any]:
    gp = {k: v["default"] for k, v in GLOBAL_PARAMS.items()}
    if any(w in text for w in ("lead-free", "lead free", "non-toxic", "nontoxic", "no toxic", "penalize toxic")):
        gp["penalize_toxic"] = 1
    elif any(w in text for w in ("allow toxic", "ignore toxic", "keep pb")):
        gp["penalize_toxic"] = 0
    if any(w in text for w in ("earth-abundant", "earth abundant", "no precious", "cheap", "non-precious")):
        gp["penalize_precious"] = 1
    if any(w in text for w in ("include radioactive", "allow radioactive")):
        gp["exclude_radioactive"] = 0
    return gp


def _rule_parse(prompt: str) -> dict[str, Any]:
    text = (prompt or "").strip().lower()
    tier = _match_tier(text)
    tier_spec = TIERS[tier]
    apps = _match_apps(text)
    family = _match_family(text)
    gp = _default_global_params(text)

    app_params: dict[str, dict[str, Any]] = {}
    gap_lo, gap_hi = _extract_gap_window(text)
    req_elements = [el for el, kws in _ANION_HINTS.items() if any(kw in text for kw in kws)]
    if "halide" in text or "halides" in text:
        for h in ("Cl", "Br", "I", "F"):
            if h not in req_elements:
                req_elements.append(h)

    if "custom" in apps:
        cparams: dict[str, Any] = {}
        if gap_lo is not None and gap_hi is not None:
            cparams["gap_min"] = gap_lo
            cparams["gap_max"] = gap_hi
        if req_elements:
            cparams["require_any"] = ", ".join(req_elements)
        if "lead-free" in text or "lead free" in text:
            cparams["forbid"] = "Pb"
        if cparams:
            app_params["custom"] = cparams

    source = "structures"
    if any(w in text for w in ("formula", "formulas", "composition")):
        source = "formulas"
    elif "generate" in text:
        source = "generator"
    elif "materials project" in text or "mp " in f" {text} ":
        source = "mp"

    run_name = f"{apps[0]}_{family}_{tier}"
    cfg: dict[str, Any] = {
        "run_name": run_name,
        "tier": tier,
        "models": list(tier_spec["models"]),
        "fmax": tier_spec["fmax"],
        "steps": tier_spec["steps"],
        "eos": tier_spec["eos"],
        "rattle": tier_spec["rattle"],
        "md": tier_spec["md"],
        "applications": apps,
        "family": family,
        "app_params": app_params,
        "global_params": gp,
        "source": source,
    }
    if req_elements:
        cfg["required_elements"] = req_elements
    return cfg


def _sanitize_config(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an LLM-produced config against MatScreen registries."""
    cfg = dict(fallback)
    tier = raw.get("tier")
    if isinstance(tier, str) and tier in TIERS:
        cfg["tier"] = tier
        t_spec = TIERS[tier]
        cfg["models"] = list(t_spec["models"])
        for k in ("fmax", "steps", "eos", "rattle", "md"):
            cfg[k] = t_spec[k]
    apps = raw.get("applications")
    if isinstance(apps, list):
        valid_apps = [a for a in apps if isinstance(a, str) and a in APPLICATIONS]
        if valid_apps:
            cfg["applications"] = valid_apps
    fam = raw.get("family")
    if isinstance(fam, str) and fam in FAMILIES:
        cfg["family"] = fam
    if isinstance(raw.get("app_params"), dict):
        cfg["app_params"] = raw["app_params"]
    if isinstance(raw.get("global_params"), dict):
        gp = dict(cfg["global_params"])
        for k, v in raw["global_params"].items():
            if k in GLOBAL_PARAMS and isinstance(v, (int, float)):
                gp[k] = v
        cfg["global_params"] = gp
    if isinstance(raw.get("run_name"), str) and raw["run_name"].strip():
        cfg["run_name"] = raw["run_name"].strip()[:60]
    return cfg


def _llm_parse(prompt: str, api_key: str, fallback: dict[str, Any]) -> dict[str, Any]:
    """Optionally refine config via OpenAI-compatible chat API; falls back safely."""
    system_msg = (
        "Convert the materials screening request into JSON with keys: "
        f"tier (one of {list(TIERS)}), "
        f"applications (list from {list(APPLICATIONS)}), "
        f"family (one of {list(FAMILIES)}), "
        "run_name (short slug)."
    )
    payload = json.dumps({
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.strip()}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return _sanitize_config(parsed, fallback)


def nl_to_config(prompt: str, api_key: str = "") -> dict:
    """Parse a natural-language screening request into a valid MatScreen config dict.

    Works 100% offline via a deterministic keyword/rule parser. If ``api_key``
    is provided, attempts an OpenAI-compatible JSON parse and falls back to the
    offline parser on any error.
    """
    cfg = _rule_parse(prompt)
    if api_key and api_key.strip():
        try:
            return _llm_parse(prompt, api_key, cfg)
        except Exception:
            return cfg
    return cfg


def _format_stability(row: dict[str, Any]) -> str:
    parts: list[str] = []
    e_hull = row.get("E_hull_eV_atom")
    if e_hull is not None:
        eh = float(e_hull)
        if eh <= 0.025:
            verdict = "on or very close to the convex hull (likely thermodynamically stable)"
        elif eh <= 0.10:
            verdict = "moderately above the hull (potentially synthesizable / metastable)"
        else:
            verdict = "well above the hull (thermodynamically unstable or competing phases favored)"
        parts.append(f"Energy above hull is {eh:.3f} eV/atom, which is {verdict}.")
    elif row.get("stability_score") is not None:
        parts.append(
            f"Heuristic stability score is {float(row['stability_score']):.2f} (on a 0-1 scale; E_hull was not computed)."
        )
    else:
        parts.append("Thermodynamic stability (E_hull) was not evaluated in this tier.")

    dyn = row.get("dyn_stable")
    born = row.get("born_stable")
    if dyn is not None:
        parts.append(f"Phonons indicate the structure is {'dynamically stable' if dyn else 'dynamically unstable (imaginary modes)'}.")
    if born is not None:
        parts.append(f"Elastic constants indicate it is {'mechanically (Born) stable' if born else 'mechanically unstable'}.")
    return " ".join(parts)


def explain_candidate(row: dict, app_id: str = "solar") -> str:
    """Return a clear, plain-language multi-sentence explanation of a candidate row."""
    formula = row.get("reduced_formula") or row.get("formula") or row.get("name") or "Unknown material"
    name = row.get("name")
    fam_key = row.get("family")
    fam_label = row.get("family_label") or FAMILIES.get(fam_key, "") if fam_key else ""

    if row.get("status") == "error":
        err = row.get("error") or "unknown error"
        return f"{formula} failed during screening with error: {err}. Check the input structure or logs before relying on this entry."

    # 1. Identity
    header = f"{formula}"
    if name and name != formula:
        header += f" ({name})"
    if fam_label and fam_label != "Auto-detect":
        header += f", classified as {fam_label}"

    # 2. Band gap & electronic class
    gap = row.get("gap_eV")
    e_class = row.get("e_class") or "Unknown"
    pm = row.get("p_metal")
    if gap is not None:
        gap_txt = f"{header}, is predicted to be a {e_class.lower()} with an ML-estimated band gap of {float(gap):.2f} eV"
        if pm is not None:
            gap_txt += f" (metal probability {float(pm):.2f})"
        gap_txt += ". Note that this band gap is an ML screening estimate, not a DFT-accurate value."
    else:
        gap_txt = f"{header} has electronic class '{e_class}', with no band gap value recorded."

    # 3. Stability / E_hull
    stab_txt = _format_stability(row)

    # 4. Confidence & warnings
    conf_bits: list[str] = []
    if row.get("confidence") is not None:
        conf_bits.append(f"applicability confidence is {float(row['confidence']):.2f}")
    if row.get("class_confidence") is not None:
        conf_bits.append(f"electronic-class confidence is {float(row['class_confidence']):.2f}")
    if row.get("ood_flag"):
        conf_bits.append("flagged as out-of-distribution (treat predictions cautiously)")
    warnings = [str(w) for w in (row.get("warnings") or []) if w]
    if conf_bits or warnings:
        cw = "Model confidence: " + (", ".join(conf_bits) if conf_bits else "nominal") + "."
        if warnings:
            cw += " Warnings: " + "; ".join(warnings) + "."
    else:
        cw = "No applicability or model warnings were raised."

    # 5. Application score
    app_meta = APPLICATIONS.get(app_id, {})
    app_name = app_meta.get("name", app_id)
    scores = row.get("scores") or {}
    entry = scores.get(app_id)
    if isinstance(entry, dict) and entry.get("score") is not None:
        sc = float(entry["score"])
        why = entry.get("why") or []
        why_txt = f" Key factors: {'; '.join(why[:3])}." if why else ""
        app_txt = f"For {app_name}, it scores {sc:.1f}/100.{why_txt}"
    elif row.get("score") is not None:
        app_txt = f"For {app_name}, its overall screening score is {float(row['score']):.1f}/100."
    else:
        app_txt = f"No numerical score was computed for {app_name}."

    return " ".join([gap_txt, stab_txt, cw, app_txt])


def _row_score(row: dict[str, Any], primary_app: str) -> float:
    scores = row.get("scores") or {}
    entry = scores.get(primary_app)
    if isinstance(entry, dict) and entry.get("score") is not None:
        return float(entry["score"])
    if row.get("score") is not None:
        return float(row["score"])
    return -1.0


def summarize_run(results: list[dict], cfg: dict) -> str:
    """Return a concise plain-language summary of top candidates and warnings."""
    if not results:
        return "No candidates were screened in this run."

    apps = cfg.get("applications") or ["classify"]
    primary_app = apps[0]
    app_name = APPLICATIONS.get(primary_app, {}).get("name", primary_app)
    tier = cfg.get("tier", "lite")
    tier_label = TIERS.get(tier, {}).get("label", tier)

    ok_rows = [r for r in results if r.get("status", "ok") != "error"]
    err_rows = [r for r in results if r.get("status") == "error"]

    lines: list[str] = [
        f"Screened {len(results)} candidate(s) using the {tier_label} tier for {app_name}: "
        f"{len(ok_rows)} succeeded and {len(err_rows)} failed."
    ]

    ranked = sorted(ok_rows, key=lambda r: _row_score(r, primary_app), reverse=True)
    top = ranked[:3]
    if top:
        top_strs: list[str] = []
        for idx, r in enumerate(top, 1):
            label = r.get("reduced_formula") or r.get("formula") or r.get("name") or f"#{idx}"
            sc = _row_score(r, primary_app)
            sc_txt = f"score {sc:.1f}/100" if sc >= 0 else "unscored"
            gap = r.get("gap_eV")
            gap_txt = f", gap {float(gap):.2f} eV" if gap is not None else ""
            eh = r.get("E_hull_eV_atom")
            eh_txt = f", E_hull {float(eh):.3f} eV/atom" if eh is not None else ""
            top_strs.append(f"{idx}. {label} ({sc_txt}{gap_txt}{eh_txt})")
        lines.append("Top candidates: " + "; ".join(top_strs) + ".")

    warn_counts: dict[str, int] = {}
    n_warned = 0
    for r in results:
        ws = [str(w) for w in (r.get("warnings") or []) if w]
        if ws:
            n_warned += 1
            for w in ws:
                warn_counts[w] = warn_counts.get(w, 0) + 1

    if n_warned:
        common = sorted(warn_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
        common_txt = "; ".join(f"{w} ({c}x)" for w, c in common)
        lines.append(f"Warnings were raised for {n_warned} candidate(s); most common: {common_txt}.")
    else:
        lines.append("No warnings were raised across the screened candidates.")

    lines.append("All ML-predicted gaps, energies, and scores are screening estimates; verify top hits with DFT.")
    return " ".join(lines)
