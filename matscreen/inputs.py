"""
Input collection. Three kinds of input:

  structures : a folder (or single file) of CIF / POSCAR / CONTCAR / vasprun.xml / xyz / ...
  formulas   : a CSV / TXT / XLSX file or pasted list of chemical formulas
  generator  : a formula template like "{A}{B}O3" + element lists -> combinatorial library
"""
from __future__ import annotations

import csv
import fnmatch
import itertools
import re
from pathlib import Path

STRUCT_EXT = {".cif", ".vasp", ".poscar", ".xyz", ".extxyz", ".xsf", ".res", ".gen", ".pdb", ".cell",
              ".json", ".traj", ".in", ".pwi", ".lammps", ".data"}
STRUCT_NAMES = ("POSCAR", "CONTCAR", "vasprun.xml")
SKIP_DIRS = {"__pycache__", ".git", "node_modules"}


def _is_structure_file(p: Path, patterns):
    if patterns:
        return any(fnmatch.fnmatch(p.name, pat.strip()) for pat in patterns if pat.strip())
    if p.suffix.lower() in STRUCT_EXT:
        return True
    return any(p.name.upper().startswith(n.upper()) for n in STRUCT_NAMES)


def find_structure_files(path: str, recursive=True, pattern="", limit=100000):
    p = Path(path)
    pats = [x for x in re.split(r"[;,]", pattern or "") if x.strip()]
    if p.is_file():
        return [p]
    if not p.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {path}")
    it = p.rglob("*") if recursive else p.glob("*")
    out = []
    for f in it:
        if any(part in SKIP_DIRS for part in f.parts):
            continue
        if f.is_file() and _is_structure_file(f, pats):
            out.append(f)
            if len(out) >= limit:
                break
    return sorted(out)


def read_structure(path: Path):
    """Read any structure file -> ASE Atoms. Falls back to pymatgen for difficult CIFs."""
    from ase.io import read
    name = path.name.lower()
    try:
        if name.endswith("vasprun.xml"):
            return read(str(path), index=-1, format="vasp-xml")
        if name.startswith(("poscar", "contcar")) or name.endswith((".vasp", ".poscar")):
            return read(str(path), format="vasp")
        return read(str(path))
    except Exception as e1:
        if name.endswith(".cif") or name.endswith(".json"):
            try:
                from pymatgen.core import Structure
                from pymatgen.io.ase import AseAtomsAdaptor
                s = Structure.from_file(str(path))
                if not s.is_ordered:
                    raise ValueError("structure has partial occupancies (disorder) - order it first, "
                                     "e.g. with VESTA / pymatgen OrderDisorderedStructureTransformation")
                return AseAtomsAdaptor.get_atoms(s)
            except Exception as e2:
                raise ValueError(f"could not read {path.name}: {e2}") from e2
        raise ValueError(f"could not read {path.name}: {e1}") from e1


FORMULA_RE = re.compile(r"^\s*(\(?[A-Z][a-z]?[\d.]*\)?[\d.]*)+\s*$")


def _looks_like_formula(s: str) -> bool:
    s = s.strip()
    if not s or len(s) > 80 or not FORMULA_RE.match(s):
        return False
    try:
        from pymatgen.core import Composition
        Composition(s)
        return True
    except Exception:
        return False


def read_formula_file(path: str, column: str = ""):
    p = Path(path)
    rows = []
    if p.suffix.lower() in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(p)
        rows = [df.columns.tolist()] + df.astype(str).values.tolist()
    else:
        text = p.read_text(encoding="utf-8", errors="replace")
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t ") if ("," in text or ";" in text or "\t" in text) else None
        if dialect:
            rows = list(csv.reader(text.splitlines(), dialect))
        else:
            rows = [[l] for l in text.splitlines()]
    rows = [r for r in rows if r and any(c.strip() for c in r)]
    if not rows:
        return []
    header = [c.strip() for c in rows[0]]
    col = None
    if column and column in header:
        col = header.index(column)
        body = rows[1:]
    else:
        for name in ("formula", "Formula", "composition", "Composition", "pretty_formula", "material"):
            if name in header:
                col = header.index(name); body = rows[1:]
                break
        if col is None:
            body = rows[1:] if not any(_looks_like_formula(c) for c in rows[0]) else rows
            for j in range(len(header)):
                vals = [r[j] for r in body[:20] if len(r) > j]
                if vals and sum(_looks_like_formula(v) for v in vals) >= max(1, len(vals) // 2):
                    col = j
                    break
    if col is None:
        raise ValueError("no column with chemical formulas found (name it 'formula')")
    out = []
    for r in body:
        if len(r) > col and _looks_like_formula(r[col]):
            out.append(r[col].strip())
    return out


def parse_formula_text(text: str):
    toks = re.split(r"[\s,;]+", text or "")
    return [t for t in toks if t and _looks_like_formula(t)]


def generate_formulas(template: str, sites: dict, charge_balanced_only=True, limit=20000):
    """template like '{A}{B}O3' or '{A}2{B}{C}O6'; sites = {'A': 'La,Nd,Sm', 'B': 'Ni,Cu'}"""
    keys = re.findall(r"\{(\w+)\}", template)
    lists = []
    for k in keys:
        v = sites.get(k, "")
        els = [e.strip() for e in (v if isinstance(v, list) else str(v).split(",")) if e.strip()]
        if not els:
            raise ValueError(f"no elements given for site {{{k}}}")
        lists.append(els)
    out, seen = [], set()
    from .features import charge_balanced
    for combo in itertools.product(*lists):
        if len(set(combo)) < len(combo):
            continue
        f = template
        for k, e in zip(keys, combo):
            f = f.replace("{" + k + "}", e, 1)
        if f in seen:
            continue
        seen.add(f)
        if charge_balanced_only and not charge_balanced(f):
            continue
        out.append({"formula": f, "sites": dict(zip(keys, combo))})
        if len(out) >= limit:
            break
    return out


def collect(cfg: dict, log=print):
    """Return the list of items to screen (atoms are loaded lazily by the worker)."""
    src = cfg.get("source", "structures")
    items = []
    if src == "structures":
        files = find_structure_files(cfg["input_path"], cfg.get("recursive", True), cfg.get("pattern", ""))
        base = Path(cfg["input_path"])
        base = base.parent if base.is_file() else base
        for f in files:
            try:
                rel = str(f.relative_to(base))
            except ValueError:
                rel = f.name
            items.append({"name": rel, "path": str(f), "kind": "structure"})
    elif src == "formulas":
        forms = []
        if cfg.get("input_path"):
            forms += read_formula_file(cfg["input_path"], cfg.get("formula_column", ""))
        forms += parse_formula_text(cfg.get("formula_text", ""))
        seen = set()
        for f in forms:
            if f not in seen:
                seen.add(f)
                items.append({"name": f, "formula": f, "kind": "formula"})
    elif src == "generator":
        gen = generate_formulas(cfg.get("template", "{A}{B}O3"), cfg.get("sites", {}),
                                cfg.get("charge_balanced_only", True))
        for g in gen:
            items.append({"name": g["formula"], "formula": g["formula"], "kind": "formula", "sites": g["sites"]})
    else:
        raise ValueError(f"unknown input source {src}")
    mx = int(cfg.get("max_items") or 0)
    if mx and len(items) > mx:
        log(f"limiting to the first {mx} of {len(items)} items (setting 'max items')")
        items = items[:mx]
    return items
