"""Evidence records for generated reports: every number in a report comes from a result record (JSON) that is checked
before it is printed.  A record that is missing, failed, incomplete, not converged or STALE (made from other inputs than
the current parameters / sources) is never quoted: the report prints "not evaluated - OPEN (<reason>)" instead.

Copy into the project (e.g. src/<pkg>/evidence.py).

Writing a record (in the analysis / FE / check code):
    from evidence import stamp
    rec = stamp(dict(results=..., assumptions=[...], method="...", limitations=[...]), root, INPUTS)
    INPUTS = ["src/mypkg/params.py", "src/mypkg/cad"]        # files / folders the result depends on

Reading it (in the report generator):
    from evidence import load, fmt, status
    ev = load("08_SIMULATIONS/fea/rod.json", root, INPUTS, require_converged="convergence")
    line = f"Rod peak stress: {fmt(ev, 'results.peak_MPa', '{:.0f} MPa')}"     # '412 MPa' or 'not evaluated - OPEN (stale: ...)'

Status words for requirements / acceptance tables: COMPLETE, PARTIAL, UNVERIFIED, NOT ASSESSABLE, OPEN (see status()).

    python evidence.py check 08_SIMULATIONS/fea/*.json --root . --inputs src/mypkg/params.py src/mypkg/cad
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import hashlib
import json
import os
import subprocess

STATUSES = ("COMPLETE", "PARTIAL", "UNVERIFIED", "NOT ASSESSABLE", "OPEN")
SKIP_DIRS = {"__pycache__", ".git", ".venv", ".cache"}


def inputs_digest(root, inputs):
    """sha1 over the content of the input files (folders: every file below, sorted, caches skipped), 12 hex digits."""
    h = hashlib.sha1()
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


def _git(root):
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True)
        return r.stdout.strip() or None
    except OSError:
        return None


def stamp(record, root, inputs):
    """Add provenance: inputs, their digest, git commit and time.  Call it when the result is produced."""
    return dict(record, provenance=dict(inputs=list(inputs), inputs_digest=inputs_digest(root, inputs), git=_git(root),
                                        created=_dt.datetime.now().isoformat(timespec="seconds")))


class Evidence:
    def __init__(self, path, record=None, reason=None):
        self.path, self.record, self.reason = path, record, reason

    @property
    def ok(self):
        return self.record is not None

    def __repr__(self):
        return f"Evidence({self.path}: {'ok' if self.ok else self.reason})"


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
    """Return an Evidence; .record is None (and .reason says why) unless the record can be quoted.
    inputs: when given, the record's provenance digest must match the current inputs (else 'stale').
    require_converged: dotted key of a convergence verdict (dict with 'status' or a status string) that must be CONVERGED.
    require_complete: dotted key that, when present, must be true (e.g. an interference report's meta.complete)."""
    full = os.path.join(root, path)
    stem = full[:-5] if full.endswith(".json") else full
    if os.path.exists(stem + "_FAILED.json"):
        return Evidence(path, reason="failed: " + json.load(open(stem + "_FAILED.json", encoding="utf-8")).get("error", "see the _FAILED record")[:160])
    if not os.path.exists(full):
        return Evidence(path, reason="missing: not run")
    try:
        rec = json.load(open(full, encoding="utf-8"))
    except ValueError as e:
        return Evidence(path, reason=f"unreadable: {e}")
    if str(rec.get("status", "valid")).lower() not in ("valid", "ok", "complete", "passed"):
        return Evidence(path, reason=f"status {rec.get('status')}")
    c = _get(rec, require_complete) if require_complete else None
    if c is False:
        return Evidence(path, reason="incomplete: " + "; ".join(map(str, _get(rec, "meta.problems") or []))[:160])
    if inputs is not None:
        want = inputs_digest(root, inputs)
        got = _get(rec, "provenance.inputs_digest") or rec.get("inputs_digest")
        if got is None:
            return Evidence(path, reason="no provenance: cannot tell whether it matches the current inputs")
        if got != want:
            return Evidence(path, reason=f"stale: made from other inputs ({got}, now {want}) - re-run")
    if require_converged:
        v = _get(rec, require_converged)
        st = v.get("status") if isinstance(v, dict) else v
        if st != "CONVERGED":
            return Evidence(path, reason=f"not converged ({st or 'no convergence record'})")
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
    """Honest status word for a requirement / acceptance row.
    evaluated: a valid record exists; meets: the criterion is met (None = no criterion); assessable: the method can
    separate good from bad with the data available; verified: the evidence is complete (not targeted / sampled only)."""
    if not assessable:
        return "NOT ASSESSABLE"
    if not evaluated:
        return "OPEN"
    if not verified:
        return "UNVERIFIED"
    if partial or meets is False:
        return "PARTIAL"
    return "COMPLETE"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("records", nargs="+")
    ap.add_argument("--root", default=".")
    ap.add_argument("--inputs", nargs="*", help="inputs the records must match (omit to skip the staleness check)")
    a = ap.parse_args()
    paths = sorted({p for pat in a.records for p in (glob.glob(os.path.join(a.root, pat)) or [os.path.join(a.root, pat)])})
    bad = 0
    for p in paths:
        if p.endswith(".stale.json"):
            continue
        if p.endswith("_FAILED.json"):
            if p[:-12] + ".json" not in paths:          # a failure with no result file next to it
                bad += 1
                print(f"FAIL {os.path.relpath(p, a.root)}  - " + json.load(open(p, encoding="utf-8")).get("error", "")[:160])
            continue
        ev = load(os.path.relpath(p, a.root), a.root, a.inputs)
        bad += not ev.ok
        print(f"{'OK  ' if ev.ok else 'OPEN'} {os.path.relpath(p, a.root)}" + ("" if ev.ok else f"  - {ev.reason}"))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
