"""Evidence records for generated reports: every number in a report comes from a result record (JSON) that is checked
before it is printed.  A record that is missing, failed, incomplete, not converged or STALE (made from other inputs than
the current parameters / sources) is never quoted: the report prints "not evaluated - OPEN (<reason>)" instead.

Copy into the project (e.g. src/<pkg>/evidence.py; new_project.py does it).  Keep the input lists in ONE place
(template: src/<pkg>/inputs.py) and use them for stamping, loading and the interference checker's --stamp-inputs-from.

Writing a record (in the analysis / FE / check code):
    from evidence import stamp
    rec = stamp(dict(status="valid", results=..., method="...", assumptions=[...], limitations=[...]), ROOT, inputs.FE)

Reading it (in the report generator):
    from evidence import load, fmt, status_of
    ev = load("08_SIMULATIONS/fea/rod.json", ROOT, inputs.FE)
    ev = load("08_SIMULATIONS/fea/conv_fillet.json", ROOT, inputs.FE, require_converged="verdict")   # convergence record
    line = f"Rod peak stress: {fmt(ev, 'results.peak_MPa', '{:.0f} MPa')}"    # '412 MPa' or 'not evaluated - OPEN (stale: ...)'
    row_status = status_of(ev, meets=ev.ok and ev.record["results"]["factor"] >= P.factor_min)

Status words (requirements / acceptance): COMPLETE, PARTIAL, UNVERIFIED, NOT ASSESSABLE, OPEN.  status_of() maps a loaded
record: missing / failed / stale -> OPEN; incomplete / not converged / targeted -> UNVERIFIED; criterion missed -> PARTIAL.

    python evidence.py check "08_SIMULATIONS/fea/*.json" --root . --inputs-from mypkg.inputs:FE
    python evidence.py check "06_ASSEMBLIES/interference_report.json" --inputs-from mypkg.inputs:GEOMETRY
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import hashlib
import importlib
import json
import os
import subprocess
import sys

STATUSES = ("COMPLETE", "PARTIAL", "UNVERIFIED", "NOT ASSESSABLE", "OPEN")
SKIP_DIRS = {"__pycache__", ".git", ".venv", ".cache"}


def inputs_digest(root, inputs, strict=False):
    """sha1 over the content of the input files (folders: every file below, sorted, caches skipped), 12 hex digits.
    strict: a missing input raises (a typo or the wrong working folder must not produce a plausible digest)."""
    h = hashlib.sha1()
    missing = [x for x in inputs if not os.path.exists(os.path.join(root, x))]
    if missing and strict:
        raise FileNotFoundError(f"inputs not found under {root}: {missing}")
    for item in sorted(inputs):
        path = os.path.join(root, item)
        files = []
        if os.path.isdir(path):
            for d, dirs, fs in os.walk(path):
                dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
                files += [os.path.join(d, f) for f in sorted(fs) if not f.endswith(".pyc")]
        elif os.path.exists(path):
            files = [path]
        else:
            h.update(f"missing:{item}".encode())
        for f in files:
            h.update(os.path.relpath(f, root).replace("\\", "/").encode())
            with open(f, "rb") as fh:
                h.update(fh.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def git_commit(root):
    """Short commit, with '+uncommitted' when the working tree differs from it."""
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            return None
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=root, capture_output=True, text=True).stdout.strip()
        return r.stdout.strip() + ("+uncommitted" if dirty else "")
    except OSError:
        return None


def stamp(record, root, inputs):
    """Add provenance: inputs, their digest (missing inputs raise), git commit and time.  Call it when the result is made."""
    return dict(record, provenance=dict(inputs=list(inputs), inputs_digest=inputs_digest(root, inputs, strict=True),
                                        git=git_commit(root), created=_dt.datetime.now().isoformat(timespec="seconds")))


class Evidence:
    """kind: None when the record can be quoted, else missing / failed / unreadable / invalid / incomplete / stale /
    unprovenanced / unconverged."""

    def __init__(self, path, record=None, reason=None, kind=None):
        self.path, self.record, self.reason, self.kind = path, record, reason, kind

    @property
    def ok(self):
        return self.record is not None

    def __repr__(self):
        return f"Evidence({self.path}: {'ok' if self.ok else self.kind + ': ' + self.reason})"


def _get(d, dotted):
    for k in dotted.split("."):
        if isinstance(d, dict) and k in d:
            d = d[k]
        elif isinstance(d, list) and k.isdigit() and int(k) < len(d):
            d = d[int(k)]
        else:
            return None
    return d


def load(path, root=".", inputs=None, require_converged=None, require_complete="meta.complete"):
    """Return an Evidence; .record is None (and .reason / .kind say why) unless the record can be quoted.
    inputs: when given, the record's provenance digest must match the current inputs (else 'stale').
    require_converged: dotted key of a convergence verdict - a string or a dict with 'verdict' (or 'status') - that must
    be CONVERGED.  For a convergence_study record use 'verdict'; for a record that embeds one, e.g. 'convergence.verdict'.
    require_complete: dotted key that, when present, must be true (e.g. an interference report's meta.complete)."""
    full = os.path.join(root, path)
    stem = full[:-5] if full.endswith(".json") else full
    if os.path.exists(stem + "_FAILED.json"):
        err = json.load(open(stem + "_FAILED.json", encoding="utf-8")).get("error", "see the _FAILED record")
        return Evidence(path, reason="failed: " + str(err)[:160], kind="failed")
    if not os.path.exists(full):
        return Evidence(path, reason="missing: not run", kind="missing")
    try:
        rec = json.load(open(full, encoding="utf-8"))
    except ValueError as e:
        return Evidence(path, reason=f"unreadable: {e}", kind="unreadable")
    if str(rec.get("status", "valid")).lower() not in ("valid", "ok", "complete", "passed"):
        return Evidence(path, reason=f"status {rec.get('status')}", kind="invalid")
    if inputs is not None:
        want = inputs_digest(root, inputs)
        got = _get(rec, "provenance.inputs_digest") or rec.get("inputs_digest")
        if got is None:
            return Evidence(path, reason="no provenance: cannot tell whether it matches the current inputs", kind="unprovenanced")
        if got != want:
            return Evidence(path, reason=f"stale: made from other inputs ({got}, now {want}) - re-run", kind="stale")
    c = _get(rec, require_complete) if require_complete else None
    if c is False:
        return Evidence(path, reason="incomplete: " + "; ".join(map(str, _get(rec, "meta.problems") or []))[:160], kind="incomplete")
    if require_converged:
        v = _get(rec, require_converged)
        st = (v.get("verdict") or v.get("status")) if isinstance(v, dict) else v
        if st != "CONVERGED":
            return Evidence(path, reason=f"not converged ({st or 'no convergence verdict at ' + require_converged})", kind="unconverged")
    return Evidence(path, rec)


def fmt(ev, key, pattern="{}", open_text="not evaluated - OPEN"):
    """The formatted value, or 'not evaluated - OPEN (reason)'.  Never falls back to an old number."""
    if not ev.ok:
        return f"{open_text} ({ev.reason})"
    v = _get(ev.record, key)
    if v is None:
        return f"{open_text} (no '{key}' in {ev.path})"
    return pattern.format(v)


def status(evaluated, meets=None, assessable=True, verified=True, partial=False):
    """Status word from booleans.  evaluated: a valid record exists; meets: the criterion is met (None = no criterion);
    assessable: the method can separate good from bad with the available data; verified: the evidence is complete
    (not targeted, sampled, incomplete or unconverged)."""
    if not assessable:
        return "NOT ASSESSABLE"
    if not evaluated:
        return "OPEN"
    if not verified:
        return "UNVERIFIED"
    if partial or meets is False:
        return "PARTIAL"
    return "COMPLETE"


def status_of(ev, meets=None, assessable=True, targeted=False, partial=False):
    """Status word for a loaded record: incomplete / unconverged evidence is UNVERIFIED (a result exists, the evidence
    is not complete); missing / failed / stale / invalid is OPEN."""
    if not assessable:
        return "NOT ASSESSABLE"
    if not ev.ok:
        return "UNVERIFIED" if ev.kind in ("incomplete", "unconverged") else "OPEN"
    return status(True, meets=meets, verified=not targeted, partial=partial)


def inputs_from(spec, path="src"):
    """'mypkg.inputs:FE' -> the list (module imported with `path` on sys.path)."""
    mod, attr = spec.split(":")
    sys.path.insert(0, os.path.abspath(path))
    return list(getattr(importlib.import_module(mod), attr))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("records", nargs="+")
    ap.add_argument("--root", default=".")
    ap.add_argument("--inputs", nargs="*", help="inputs the records must match (omit both to skip the staleness check)")
    ap.add_argument("--inputs-from", help="MODULE:ATTR holding the input list, e.g. mypkg.inputs:FE")
    a = ap.parse_args()
    inputs = (a.inputs or []) + (inputs_from(a.inputs_from, os.path.join(a.root, "src")) if a.inputs_from else [])
    paths = sorted({p for pat in a.records for p in (glob.glob(os.path.join(a.root, pat)) or [os.path.join(a.root, pat)])})
    bad = 0
    for p in paths:
        if p.endswith(".stale.json"):
            continue
        if p.endswith("_FAILED.json"):
            if p[:-12] + ".json" not in paths:          # a failure with no result file next to it
                bad += 1
                print(f"FAIL {os.path.relpath(p, a.root)}  - " + str(json.load(open(p, encoding="utf-8")).get("error", ""))[:160])
            continue
        ev = load(os.path.relpath(p, a.root), a.root, inputs if (a.inputs is not None or a.inputs_from) else None)
        bad += not ev.ok
        print(f"{'OK  ' if ev.ok else 'OPEN'} {os.path.relpath(p, a.root)}" + ("" if ev.ok else f"  - {ev.reason}"))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
