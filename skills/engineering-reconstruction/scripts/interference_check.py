"""Interference checker skeleton (build123d / OpenCascade): static all-pairs check, kinematic sweep over a list of states
(crank angles, phaser or actuator extremes, fine steps near events), expected-contact rules and minimum-clearance
watches.  It never returns a partial result silently: the report says complete = false and the process exits 3 when any
worker failed, any candidate pair was not decided, or the merged shares do not add up.

Copy into the project's tools/ folder.  The project supplies a model module (template: src/<pkg>/model.py):

    def parts(state: dict) -> list[tuple[str, Shape]]   # unique instance name, positioned solid, for one state
    STATIC_STATE = {"angle": 0.0}                       # state of the static all-pairs check
    STATES = [{"angle": 0.0}, ...]                      # kinematic states (coarse step + fine windows + extremes)
    MOVING = r"^(crank|rod|piston|valve)"               # kinematic check: only pairs with a moving part (optional)
    EXPECTED = [(regex_a, regex_b, reason[, max_overlap_mm3[, min_overlap_mm3]]), ...]   # intended contacts / fits
    WATCH = [(regex_a, regex_b, min_clearance_mm, label), ...]       # minimum clearances, checked in every state

Names are matched with re.match (from the start).  An EXPECTED rule without limits is accepted without a boolean; with
max_overlap_mm3 the overlap is measured and a larger one is a clash ("exceeds the expected fit"); with min_overlap_mm3 a
smaller one is "fit_missing" (a press fit whose bore came out larger than the pin).  Every rule's use is counted and
rules that never matched are listed (a stale rule hides nothing today but may hide a real clash after a rename).

    python tools/interference_check.py mypkg.model --static --kinematic --workers 2 --out 06_ASSEMBLIES/interference_report.json \
        --stamp-inputs-from mypkg.inputs:GEOMETRY        # provenance: the report rejects this result after a geometry change
    python tools/interference_check.py mypkg.model --static --only "^rod" --out scratch/rod_check.json   # targeted (not acceptance)
    python tools/interference_check.py --self-test                                                       # proves the classifier

Statuses: clear, contact (touching or overlap <= --tol), clash, expected, fit_missing, error.  Each worker rebuilds the model, so RAM
is about workers x one model build: measure one build first (regen_runner peak_gb) and pass --ram-per-worker-gb.
Exit codes: 0 complete; 1 complete but clashes / watch violations and --fail-on-clash; 3 incomplete (never trust it).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FUSE_NOISE = 5e-6   # relative volume noise of OCC's mass properties on clipped pieces (measured on a 7-litre casting:
                    # residuals of -0.9 .. +0.5 mm3 on pieces of 5e3 .. 3.3e6 mm3); limit = max(tol, FUSE_NOISE * pieces)
BBOX_PAD = 0.05     # mm: boxes closer than this count as overlapping, so touching parts become candidates


# ----------------------------------------------------------------------------------------------------- geometry helpers
def _vol(shape):
    if shape is None:
        return None
    try:
        return float(shape.volume)
    except Exception:
        return None


def instances(parts):
    """[(name, shape, lo, hi)] with bounding boxes; duplicate names get #k so every instance is unique."""
    out, seen = [], {}
    for name, shape in parts:
        k = seen.get(name, 0)
        seen[name] = k + 1
        bb = shape.bounding_box()
        out.append((name if k == 0 else f"{name}#{k}", shape, (bb.min.X, bb.min.Y, bb.min.Z), (bb.max.X, bb.max.Y, bb.max.Z)))
    return out


def base(name):
    return name.split("#", 1)[0]


def candidate_pairs(inst, only=None, moving=None):
    """Index pairs whose bounding boxes overlap (within BBOX_PAD).  only / moving: regexes; a pair is kept only if a part
    matches (targeted check / kinematic check)."""
    order = sorted(range(len(inst)), key=lambda i: inst[i][2][0])
    pairs = []
    for ii, i in enumerate(order):
        a = inst[i]
        for j in order[ii + 1:]:
            b = inst[j]
            if b[2][0] > a[3][0] + BBOX_PAD:
                break
            if any(a[2][d] > b[3][d] + BBOX_PAD or b[2][d] > a[3][d] + BBOX_PAD for d in range(3)):
                continue
            if only and not (only.match(a[0]) or only.match(b[0])):
                continue
            if moving and not (moving.match(a[0]) or moving.match(b[0])):
                continue
            pairs.append((min(i, j), max(i, j)))
    return sorted(pairs)


def rule_for(rules, a, b):
    for k, r in enumerate(rules):
        pa, pb = r[0], r[1]
        if (re.match(pa, base(a)) and re.match(pb, base(b))) or (re.match(pa, base(b)) and re.match(pb, base(a))):
            return k, r
    return None, None


def clipped_overlap(a, b, pad=1.0):
    """For touching pairs (common empty or failed): cut both solids to their bounding-box overlap + pad, then evaluate the
    common and the fuse residual V(a') + V(b') - V(a' + b') of the small pieces.  Clipping keeps the volume noise
    proportional to the pieces, not to a whole casting.  Returns (common or None, fuse residual, noise limit)."""
    from build123d import Box, Pos
    lo = [max(a[2][d], b[2][d]) - pad for d in range(3)]
    hi = [min(a[3][d], b[3][d]) + pad for d in range(3)]
    box = Pos(*[(l + h) / 2 for l, h in zip(lo, hi)]) * Box(*[h - l for l, h in zip(lo, hi)])
    ca, cb = a[1] & box, b[1] & box
    va, vb = _vol(ca) or 0.0, _vol(cb) or 0.0
    if va == 0.0 or vb == 0.0:
        return 0.0, 0.0, 0.0
    vc = _vol(ca & cb)
    vf = va + vb - (_vol(ca + cb) or 0.0)
    return vc, vf, FUSE_NOISE * (va + vb)


def check_pair(a, b, tol, rules, used):
    k, rule = rule_for(rules, a[0], b[0])
    row = dict(a=a[0], b=b[0])
    vmax = rule[3] if rule is not None and len(rule) > 3 else None
    vmin = rule[4] if rule is not None and len(rule) > 4 else None
    if rule is not None:
        used[k] = used.get(k, 0) + 1
        row["reason"] = rule[2]
        if vmax is None and vmin is None:
            return dict(row, status="expected")
    try:
        common = a[1] & b[1]
        v = _vol(common)
        err = None
    except Exception as e:  # OCC can raise on degenerate geometry
        v, err = None, repr(e)[:80]
    if rule is not None:
        if v is None:
            return dict(row, status="error", note=f"expected-fit overlap could not be measured ({err or 'common failed'})")
        if vmax is not None and v > vmax:
            return dict(row, status="clash", volume_mm3=round(v, 3), note=f"exceeds the expected fit ({vmax} mm3 max)")
        if vmin is not None and v < vmin:
            return dict(row, status="fit_missing", volume_mm3=round(v, 3),
                        note=f"expected fit missing: overlap {v:.3f} mm3 < {vmin} mm3 (part loose in its seat?)")
        return dict(row, status="expected", volume_mm3=round(v, 3), note=f"fit within [{vmin}, {vmax}] mm3")
    if v is not None and v > tol:
        return dict(row, status="clash", volume_mm3=round(v, 3), by="common")
    if v is not None and v > 0.0:
        return dict(row, status="contact", volume_mm3=round(v, 3), by="common")
    # empty (0 or None) or failed common: distance first, then the clipped check for touching pairs
    try:
        dist = float(a[1].distance_to(b[1]))
    except Exception:
        dist = None
    if dist is not None and dist > 1e-3:
        return dict(row, status="clear", distance_mm=round(dist, 4), by="distance")
    try:
        vc, vf, noise = clipped_overlap(a, b)
    except Exception as e:
        return dict(row, status="error", note=f"common {'failed' if err else 'empty'}, clipped check failed: {repr(e)[:80]}")
    lim = max(tol, noise)
    clash = (vc is not None and vc > tol) or vf > lim
    return dict(row, status="clash" if clash else "contact", volume_mm3=round(max(vc or 0.0, vf, 0.0), 3) if clash else 0.0,
                by="clipped", clipped_common_mm3=None if vc is None else round(vc, 3), fuse_residual_mm3=round(vf, 3),
                fuse_limit_mm3=round(lim, 3), distance_mm=dist, note=err or "common empty")


def watch_rows(inst, watch):
    """Minimum clearance of every instance pair matching a WATCH rule (exact distances, not bounding boxes)."""
    rows = []
    for k, (pa, pb, dmin, label) in enumerate(watch):
        best = None
        for i, a in enumerate(inst):
            for j, b in enumerate(inst):
                if j <= i or not ((re.match(pa, base(a[0])) and re.match(pb, base(b[0]))) or (re.match(pa, base(b[0])) and re.match(pb, base(a[0])))):
                    continue
                try:
                    d = float(a[1].distance_to(b[1]))
                except Exception as e:
                    rows.append(dict(rule=k, label=label, a=a[0], b=b[0], status="error", note=repr(e)[:80]))
                    continue
                if best is None or d < best["distance_mm"]:
                    best = dict(rule=k, label=label, a=a[0], b=b[0], distance_mm=round(d, 4), min_mm=dmin)
        if best is None:
            rows.append(dict(rule=k, label=label, status="no_match", note="no instance pair matches this WATCH rule"))
        else:
            best["status"] = "violation" if best["distance_mm"] < dmin else "ok"
            rows.append(best)
    return rows


def inputs_digest(root, inputs):
    """Same algorithm as evidence.inputs_digest: lets the report reject an interference report made from older inputs."""
    h = hashlib.sha1()
    for item in sorted(inputs):
        path = os.path.join(root, item)
        files = []
        if os.path.isdir(path):
            for d, dirs, fs in os.walk(path):
                dirs[:] = sorted(x for x in dirs if x not in {"__pycache__", ".git", ".venv", ".cache"})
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
    """Short commit, with '+uncommitted' when the working tree differs from it (the result then is not reproducible from
    the commit alone)."""
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            return None
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=root, capture_output=True, text=True).stdout.strip()
        return r.stdout.strip() + ("+uncommitted" if dirty else "")
    except OSError:
        return None


# ----------------------------------------------------------------------------------------------------------- worker
def load_model(spec, paths):
    for p in paths:
        if p not in sys.path:
            sys.path.insert(0, p)
    return importlib.import_module(spec)


def worker(model_spec, paths, mode, k, n, tol, only, out):
    M = load_model(model_spec, paths)
    rules = list(getattr(M, "EXPECTED", []))
    watch = list(getattr(M, "WATCH", []))
    only_re = re.compile(only) if only else None
    moving_re = re.compile(M.MOVING) if mode == "kinematic" and getattr(M, "MOVING", None) else None
    used, results, meta = {}, [], dict(mode=mode, k=k, n=n, states=[])
    t0 = time.time()
    states = [getattr(M, "STATIC_STATE", {})] if mode == "static" else list(M.STATES)[k::n]
    for si, state in enumerate(states):
        inst = instances(M.parts(dict(state)))
        pairs = candidate_pairs(inst, only_re, moving_re)
        mine = pairs[k::n] if mode == "static" else pairs
        srec = dict(state=state, instances=len(inst), candidates=len(pairs), share=len(mine), checked=0, counts={})
        for c, (i, j) in enumerate(mine, 1):
            r = check_pair(inst[i], inst[j], tol, rules, used)
            srec["counts"][r["status"]] = srec["counts"].get(r["status"], 0) + 1
            if r["status"] != "error":
                srec["checked"] += 1
            if r["status"] not in ("clear",):
                results.append(dict(r, state=state))
            if c % 50 == 0:
                print(f"  {mode} {k}/{n} state {si + 1}/{len(states)}: {c}/{len(mine)} pairs, {time.time() - t0:.0f} s", flush=True)
        if watch and (mode == "kinematic" or k == 0):
            srec["watch"] = watch_rows(inst, watch)
        meta["states"].append(srec)
        print(f"  {mode} {k}/{n} state {state}: {srec['checked']}/{srec['share']} decided {srec['counts']}", flush=True)
    meta.update(rules_used={str(i): c for i, c in used.items()}, seconds=round(time.time() - t0, 1))
    Path(out).write_text(json.dumps(dict(meta=meta, results=results), indent=1, default=str), encoding="utf-8")
    undecided = sum(s["share"] - s["checked"] for s in meta["states"])
    if undecided:
        print(f"ERROR: {mode} worker {k}/{n}: {undecided} pairs not decided (errors) - result incomplete", file=sys.stderr, flush=True)
        sys.exit(3)


# ------------------------------------------------------------------------------------------------------ orchestration
def run_phase(mode, a, tmp, paths):
    n = a.workers
    procs = []
    for k in range(n):
        out = tmp / f"{mode}_{k}_of_{n}.json"
        log = open(tmp / f"{mode}_{k}_of_{n}.log", "w", encoding="utf-8")
        cmd = [sys.executable, os.path.abspath(__file__), a.model, "--_worker", f"{mode}:{k}:{n}", "--_out", str(out),
               "--tol", str(a.tol)] + (["--only", a.only] if a.only else []) + sum((["--path", p] for p in paths), [])
        procs.append((k, out, log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUNBUFFERED="1"))))
    codes = {}
    for k, out, log, p in procs:
        codes[k] = p.wait()
        log.close()
    return codes


def merge(mode, a, tmp, codes, M):
    problems, rows, states = [], [], []
    rules_used = {}
    for k in range(a.workers):
        f = tmp / f"{mode}_{k}_of_{a.workers}.json"
        if not f.exists():
            log = (tmp / f"{mode}_{k}_of_{a.workers}.log").read_text(encoding="utf-8", errors="replace")[-1500:]
            problems.append(f"{mode} worker {k} wrote no result (exit {codes.get(k)}); log tail: {log}")
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if codes.get(k):
            problems.append(f"{mode} worker {k} exit {codes[k]}")
        rows += d["results"]
        states += d["meta"]["states"]
        for i, c in d["meta"]["rules_used"].items():
            rules_used[i] = rules_used.get(i, 0) + c
    if mode == "static":
        cands = {s["candidates"] for s in states}
        if len(cands) > 1:
            problems.append(f"static workers saw different candidate counts {sorted(cands)} - the model is not deterministic")
        share = sum(s["share"] for s in states)
        if cands and share != max(cands):
            problems.append(f"static shares add up to {share}, candidates {max(cands)}")
    else:
        want = [json.dumps(s, sort_keys=True) for s in M.STATES]
        got = sorted(json.dumps(s["state"], sort_keys=True) for s in states)
        if sorted(want) != got:
            problems.append(f"kinematic states covered {len(got)} of {len(want)}")
    undecided = sum(s["share"] - s["checked"] for s in states)
    if undecided:
        problems.append(f"{undecided} {mode} pairs not decided (status error)")
    return dict(rows=rows, states=states, problems=problems, rules_used=rules_used)


def summarise(report):
    agg = {}
    for ph in ("static", "kinematic"):
        for r in report.get(ph, {}).get("rows", []):
            if r["status"] in ("clash", "fit_missing"):
                key = " | ".join(sorted((base(r["a"]), base(r["b"])))) + ("" if r["status"] == "clash" else " (fit missing)")
                e = agg.setdefault(key, dict(pair=key, kind=r["status"], phase=set(), n=0, max_mm3=0.0))
                e["phase"].add(ph)
                e["n"] += 1
                e["max_mm3"] = max(e["max_mm3"], r.get("volume_mm3") or 0.0)
    clashes = sorted(({**e, "phase": sorted(e["phase"])} for e in agg.values()), key=lambda e: -e["max_mm3"])
    viol = [dict(w, state=s["state"]) for ph in ("static", "kinematic") for s in report.get(ph, {}).get("states", [])
            for w in s.get("watch", []) if w.get("status") in ("violation", "error", "no_match")]
    return clashes, viol


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("model", nargs="?", help="model module, e.g. mypkg.model (importable with --path / PYTHONPATH)")
    ap.add_argument("--static", action="store_true")
    ap.add_argument("--kinematic", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--ram-per-worker-gb", type=float, help="measured RAM of one model build; workers are reduced to fit free RAM")
    ap.add_argument("--tol", type=float, default=0.5, help="mm3: overlaps up to this are 'contact' (default %(default)s)")
    ap.add_argument("--only", help="regex: targeted check of pairs involving matching parts (not acceptance evidence)")
    ap.add_argument("--path", action="append", default=[], help="add to sys.path (default: ./src if it exists)")
    ap.add_argument("--out", default="interference_report.json")
    ap.add_argument("--fail-on-clash", action="store_true", help="exit 1 if the complete result has clashes or watch violations")
    ap.add_argument("--stamp-inputs", nargs="+", metavar="PATH", help="files / folders (relative to the current folder) the "
                    "geometry depends on; their digest goes into provenance so a report can reject a stale result")
    ap.add_argument("--stamp-inputs-from", metavar="MODULE:ATTR", help="take the input list from a module attribute, e.g. "
                    "mypkg.inputs:GEOMETRY - the same list the report uses, typed once")
    ap.add_argument("--self-test", action="store_true", help="classify planted boxes and exit")
    ap.add_argument("--_worker", help=argparse.SUPPRESS)
    ap.add_argument("--_out", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    paths = [str(Path(p).resolve()) for p in a.path] or ([str(Path("src").resolve())] if Path("src").is_dir() else [])
    if a._worker:
        mode, k, n = a._worker.split(":")
        return worker(a.model, paths, mode, int(k), int(n), a.tol, a.only, a._out)
    if not a.model or not (a.static or a.kinematic):
        ap.error("give a model module and --static and/or --kinematic")
    M = load_model(a.model, paths)
    if a.ram_per_worker_gb:
        try:
            import psutil
            free = psutil.virtual_memory().available / 2**30
            fit = max(1, int((free - 1.5) / (a.ram_per_worker_gb * 1.15)))
            if fit < a.workers:
                print(f"RAM: {free:.1f} GB free, {a.ram_per_worker_gb} GB per worker -> {fit} workers instead of {a.workers}", flush=True)
                a.workers = fit
        except ImportError:
            print("note: psutil not installed - worker count not checked against free RAM", flush=True)
    t0 = time.time()
    report = dict(meta=dict(model=a.model, targeted=bool(a.only), only=a.only, tol_mm3=a.tol, workers=a.workers,
                            rules=[list(r) for r in getattr(M, "EXPECTED", [])], watch=[list(w) for w in getattr(M, "WATCH", [])]))
    with tempfile.TemporaryDirectory(prefix="ic_") as td:
        tmp = Path(td)
        for mode in ("static", "kinematic"):
            if getattr(a, mode):
                print(f"[{time.strftime('%H:%M:%S')}] {mode}: {a.workers} worker(s)", flush=True)
                if mode == "kinematic" and not getattr(M, "STATES", None):
                    report[mode] = dict(rows=[], states=[], problems=["model has no STATES"], rules_used={})
                    continue
                report[mode] = merge(mode, a, tmp, run_phase(mode, a, tmp, paths), M)
    problems = [p for ph in ("static", "kinematic") for p in report.get(ph, {}).get("problems", [])]
    used = {}
    for ph in ("static", "kinematic"):
        for i, c in report.get(ph, {}).get("rules_used", {}).items():
            used[int(i)] = used.get(int(i), 0) + c
    unused = [list(r) for i, r in enumerate(getattr(M, "EXPECTED", [])) if i not in used]
    clashes, viol = summarise(report)
    st = report.get("static", {}).get("states", [])
    report["meta"].update(complete=not problems, problems=problems, minutes=round((time.time() - t0) / 60, 1),
                          static_candidates=sum(s["share"] for s in st), static_decided=sum(s["checked"] for s in st),
                          kinematic_states=len(report.get("kinematic", {}).get("states", [])),
                          kinematic_decided=sum(s["checked"] for s in report.get("kinematic", {}).get("states", [])),
                          kinematic_candidates=sum(s["share"] for s in report.get("kinematic", {}).get("states", [])),
                          rules_used={str(k): v for k, v in sorted(used.items())}, unused_rules=unused)
    report["clashes"], report["watch_violations"] = clashes, viol
    stamp = list(a.stamp_inputs or [])
    if a.stamp_inputs_from:
        mod, attr = a.stamp_inputs_from.split(":")
        stamp += list(getattr(load_model(mod, paths), attr))
    if stamp:
        missing = [x for x in stamp if not os.path.exists(x)]
        if missing:
            sys.exit(f"--stamp-inputs: not found (relative to {os.getcwd()}): {missing} - run from the project root")
        report["provenance"] = dict(inputs=stamp, inputs_digest=inputs_digest(os.getcwd(), stamp), git=git_commit(os.getcwd()),
                                    created=time.strftime("%Y-%m-%dT%H:%M:%S"))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    m = report["meta"]
    print(f"complete: {m['complete']}" + (f"  PROBLEMS: {problems}" if problems else ""))
    print(f"static: {m['static_decided']} of {m['static_candidates']} candidate pairs decided; kinematic: {m['kinematic_states']} states, "
          f"{m['kinematic_decided']} of {m['kinematic_candidates']} decided" + ("  [TARGETED - not acceptance evidence]" if a.only else ""))
    for c in clashes:
        print(f"  {'CLASH' if c['kind'] == 'clash' else 'FIT MISSING'} {c['pair']}  x{c['n']}  {'max' if c['kind'] == 'clash' else 'overlap'} "
              f"{c['max_mm3']:.2f} mm3  ({', '.join(c['phase'])})")
    for w in viol:
        print(f"  WATCH {w.get('status')}: {w.get('label')} {w.get('a', '')} | {w.get('b', '')} {w.get('distance_mm', '')} mm "
              f"(min {w.get('min_mm', '')}) at {w['state']}")
    if unused:
        print(f"  note: EXPECTED rules that matched nothing: {unused}")
    print(f"report: {a.out}")
    if problems:
        print("INCOMPLETE - do not report this as a verified result", file=sys.stderr)
        sys.exit(3)
    if a.fail_on_clash and (clashes or viol):
        sys.exit(1)


def self_test():
    """Planted cases: a real clash, a touching contact, a clear pair, an expected fit within and beyond its limit."""
    from build123d import Box, Pos
    parts = [("block", Box(20, 20, 20)),                                  # x, y, z -10 .. 10
             ("intruder", Pos(14, 0, 0) * Box(10, 10, 10)),               # x 9 .. 19: 1 x 10 x 10 = 100 mm3 real clash
             ("touching", Pos(0, 15, 0) * Box(10, 10, 10)),               # y 10 .. 20: face contact, no volume
             ("far", Pos(60, 0, 0) * Box(5, 5, 5)),                       # no candidate pair at all
             ("pin", Pos(0, 0, 12) * Box(4, 4, 4)),                       # z 10 .. 14: sits on the block face
             ("bushing", Pos(0, 0, 15.5) * Box(6, 6, 6))]                 # z 12.5 .. 18.5: 4 x 4 x 1.5 = 24 mm3 on the pin
    rules = [(r"^pin$", r"^bushing$", "press fit", 30.0), (r"^pin$", r"^block$", "pin seated on block", 5.0)]
    inst = instances(parts)
    pairs = candidate_pairs(inst)
    used = {}
    got = {tuple(sorted((inst[i][0], inst[j][0]))): check_pair(inst[i], inst[j], 0.5, rules, used)["status"] for i, j in pairs}
    want = {("block", "intruder"): "clash", ("block", "touching"): "contact", ("bushing", "pin"): "expected",
            ("block", "pin"): "expected"}
    ok = got == want
    tight = [(r"^pin$", r"^bushing$", "press fit", 10.0)]
    over = check_pair(*(inst[i] for i in next((i, j) for i, j in pairs if {inst[i][0], inst[j][0]} == {"pin", "bushing"})), 0.5, tight, {})
    ok = ok and over["status"] == "clash"
    loose = [(r"^pin$", r"^bushing$", "press fit", 60.0, 30.0)]
    miss = check_pair(*(inst[i] for i in next((i, j) for i, j in pairs if {inst[i][0], inst[j][0]} == {"pin", "bushing"})), 0.5, loose, {})
    ok = ok and miss["status"] == "fit_missing"
    print("pairs:", got)
    print("press fit with a 10 mm3 limit (24 mm3 overlap):", over["status"])
    print("press fit needing >= 30 mm3 (24 mm3 overlap):", miss["status"])
    print("SELF-TEST", "PASSED" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
