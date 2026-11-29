"""Audit the master parameter file: every parameter tagged PUB / SEC / CALC / EST, every PUB / SEC value citing a source
that exists in the research log, every EST / CALC value saying why / how - and a scan of the source tree for numeric
literals that repeat a parameter value (a dimension typed twice is a dimension that will drift).

Expects the params template interface: a module with an object P whose P.table() yields
(name, value, unit, tag, note) rows.  Source IDs are written as [S12] in the note and defined in the research log as
'| S12 |' table rows or '## S12' headings.

    python tools/params_audit.py mypkg.params --src src/mypkg --research 01_RESEARCH/RESEARCH_LOG.md
    python tools/params_audit.py mypkg.params --src src/mypkg --strict      # literal repeats are errors too

Exit codes: 0 clean; 1 errors (missing tag / source / reason; with --strict also repeated literals).
"""
from __future__ import annotations

import argparse
import ast
import importlib
import os
import re
import sys

TAGS = ("PUB", "SEC", "CALC", "EST")
# values that are mathematics, not dimensions (a parameter equal to one of them cannot be traced by this scan)
TRIVIAL = {0, 0.5, 1, 2, 180, 360, 720, 1e3, 1e6, 1e-3, 1e-6, 2.0 ** 30}
SRC_ID = re.compile(r"\[(S\d+)\]")


def research_ids(path):
    if not path or not os.path.exists(path):
        return None
    text = open(path, encoding="utf-8").read()
    return set(re.findall(r"^\|\s*(S\d+)\s*\|", text, re.M)) | set(re.findall(r"^#+\s*(S\d+)\b", text, re.M))


SETTING_KW = re.compile(r"tol|eps|frac|limit|quality|rel_|abs_|gap|factor|size|step|pad|budget|timeout|iter", re.I)
SKIP_FILES = {"fe_guards.py", "evidence.py", "cache.py"}       # generic helpers copied from the skill


def _settings(tree):
    """Constants that are tool settings, not dimensions: keyword values such as tol=0.05, function default values and the
    precision argument of round()."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg and SETTING_KW.search(node.arg):
            ids |= {id(n) for n in ast.walk(node.value)}
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "round" and len(node.args) > 1:
            ids |= {id(n) for n in ast.walk(node.args[1])}
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for dflt in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                ids |= {id(n) for n in ast.walk(dflt)}
    return ids


def literal_repeats(src, values, params_file, skip=SKIP_FILES):
    hits = []
    for d, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", ".venv", ".cache")]
        for f in files:
            path = os.path.join(d, f)
            if not f.endswith(".py") or f in skip or os.path.abspath(path) == os.path.abspath(params_file):
                continue
            try:
                tree = ast.parse(open(path, encoding="utf-8").read(), path)
            except SyntaxError as e:
                hits.append((path, e.lineno or 0, None, f"syntax error: {e.msg}"))
                continue
            settings = _settings(tree)
            for node in ast.walk(tree):
                if id(node) in settings:
                    continue
                if isinstance(node, ast.Constant) and type(node.value) in (int, float) and not isinstance(node.value, bool):
                    v = float(node.value)
                    if v in TRIVIAL or abs(v) < 1e-12 or (isinstance(node.value, int) and abs(node.value) < 10):
                        continue                         # small integers are counts and indices, not dimensions
                    names = values.get(round(v, 9))
                    if names:
                        hits.append((path, node.lineno, node.value, ", ".join(sorted(names))))
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("module", help="params module, e.g. mypkg.params")
    ap.add_argument("--path", default="src", help="added to sys.path (default src)")
    ap.add_argument("--src", help="source tree to scan for repeated literals")
    ap.add_argument("--research", default="01_RESEARCH/RESEARCH_LOG.md")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.path))
    mod = importlib.import_module(a.module)
    rows = list(mod.P.table())
    ids = research_ids(a.research)
    errors, warnings = [], []
    counts = {t: 0 for t in TAGS}
    values = {}
    for name, value, unit, tag, note in rows:
        if tag not in TAGS:
            errors.append(f"{name}: tag {tag!r} is not one of {TAGS}")
            continue
        counts[tag] += 1
        note = note or ""
        cited = SRC_ID.findall(note)
        if tag in ("PUB", "SEC"):
            if not cited:
                errors.append(f"{name} ({tag}): no source cited - write [S<n>] in the note and log the source")
            elif ids is not None:
                for s in cited:
                    if s not in ids:
                        errors.append(f"{name} ({tag}): cites {s}, which is not in {a.research}")
        if tag in ("EST", "CALC") and len(note.strip()) < 8:
            errors.append(f"{name} ({tag}): say {'why this value' if tag == 'EST' else 'how it is calculated'} in the note")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) not in TRIVIAL:
            values.setdefault(round(float(value), 9), set()).add(name)
    for mname, m in (getattr(mod, "MATERIALS", None) or {}).items():   # material data are inputs too
        src = str(m.get("source", "")).strip() if isinstance(m, dict) else ""
        if not src:
            errors.append(f"material {mname}: no 'source' - cite the data sheet / handbook ([S<n>]) or say EST and why")
        elif "[S?]" in src or "replace" in src.lower():
            warnings.append(f"material {mname}: placeholder source {src!r}")
        for s_ in SRC_ID.findall(src):
            if ids is not None and s_ not in ids:
                errors.append(f"material {mname}: cites {s_}, which is not in {a.research}")
    if ids is None:
        warnings.append(f"research log {a.research} not found - source IDs not checked")
    if a.src:
        for path, line, lit, names in literal_repeats(a.src, values, mod.__file__):
            msg = f"{os.path.relpath(path)}:{line}: literal {lit} equals parameter {names} - import it from the params file" if lit is not None else f"{path}:{line}: {names}"
            (errors if a.strict else warnings).append(msg)
    print(f"{len(rows)} parameters: " + ", ".join(f"{t} {n}" for t, n in counts.items()))
    for e in errors:
        print("ERROR  ", e)
    for w in warnings:
        print("warning", w)
    print("audit", "FAILED" if errors else "passed")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
