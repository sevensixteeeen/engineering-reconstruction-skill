"""Mesh-convergence study with a stated rule.  Verdicts a series of (element size, peak value) runs and never picks a value
on its own: the official value (finest mesh or an extrapolation) is a decision of the user, recorded with --official and
--decision.

Rule (default, change with --criterion): CONVERGED when the value changes by less than 5 % between the two finest meshes.
Also reported, because the rule alone can mislead:
  - increments that do not shrink (slope dv/dh of the last step >= 0.8 x the step before): the series is still rising by a fixed amount
    per step, so the finest value is not the limit -> the zero-size linear extrapolation of the two finest meshes is the
    candidate official value;
  - a slope that grows (ratio > 1.2), or no convergence at all: a likely SINGULARITY (re-entrant sharp corner,
    knife-edge tip, point load or point support) - the peak has no finite limit and is not a material stress;
  - requested sizes not achieved (achieved_h > 1.3 x h, e.g. gmsh clamping to MeshSizeMin): the series is INVALID.

    python convergence_study.py --values 1.0:280.5 0.7:295.6 0.5:309.7 0.35:319.8 --feature "pin groove" --unit MPa
    python convergence_study.py series.json --out 08_SIMULATIONS/fea/convergence_pin_groove.json
    python convergence_study.py series.json --official linear0 --decision D-012      # after the user decided

series.json: {"feature": "...", "unit": "MPa", "runs": [{"h": 1.0, "value": 280.5, "achieved_h": 1.05, "n_region": 900}, ...]}
(achieved_h = mean edge length in the refined region, n_region = elements there: record them as proof of refinement).

From Python (resumable - sizes already in the file are not solved again, the file is written after every solve):
    from convergence_study import study
    study(lambda h: dict(value=..., achieved_h=..., n_region=...), [1.0, 0.7, 0.5, 0.35], "out.json", feature="pin groove")

Exit codes: 0 converged; 2 not converged / invalid (the verdict is in the output either way).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

RULES = ("finest", "linear0", "richardson")


def verdict(runs, criterion=0.05):
    rs = sorted(runs, key=lambda r: -r["h"])                      # coarse -> fine
    out = dict(criterion=criterion, sizes=[r["h"] for r in rs], values=[r["value"] for r in rs], notes=[])
    bad = [r for r in rs if r.get("achieved_h") and r["achieved_h"] > 1.3 * r["h"]]
    if bad:
        out.update(verdict="INVALID", notes=[f"requested h {r['h']} not achieved (mean edge {r['achieved_h']}) - size clamped?" for r in bad])
        return out
    if len({r["h"] for r in rs}) != len(rs):
        out.update(verdict="INVALID", notes=["the same element size appears twice - one run per size"])
        return out
    if len(rs) < 2:
        out.update(verdict="NOT CONVERGED", notes=["need at least two meshes"])
        return out
    v, h = [r["value"] for r in rs], [r["h"] for r in rs]
    scale = max(abs(v[-1]), abs(v[-2]))
    change = abs(v[-1] - v[-2]) / scale if scale > 0 else 0.0
    out["change_two_finest"] = change
    inc = [v[i + 1] - v[i] for i in range(len(v) - 1)]
    out["increments"] = inc
    # judge the trend on the slope dv/dh, not on the raw increments: with shrinking size steps (0.3 / 0.2 / 0.15 mm) the raw
    # increments shrink even when the value is still a straight line in h (first order, no limit reached yet)
    slope = [inc[i] / (h[i] - h[i + 1]) for i in range(len(inc))]
    out["slopes_per_unit_h"] = slope
    ratio = slope[-1] / slope[-2] if len(slope) >= 2 and slope[-2] != 0 else None
    out["slope_ratio"] = ratio
    out["linear0"] = v[-1] + (v[-1] - v[-2]) * h[-1] / (h[-2] - h[-1])     # zero-size linear extrapolation, two finest
    out["finest"] = v[-1]
    if len(v) >= 3 and ratio is not None and 0 < ratio < 1:
        q1, q2 = h[-3] / h[-2], h[-2] / h[-1]
        if abs(q1 / q2 - 1) < 0.1:
            p = math.log(inc[-2] / inc[-1]) / math.log(q2)
            out["observed_order"] = p
            out["richardson"] = v[-1] + inc[-1] / (q2 ** p - 1)
        else:
            out["notes"].append("refinement ratios differ by > 10 %: no Richardson estimate")
    growing = ratio is not None and ratio > 1.2 and (inc[-1] * inc[-2] > 0)
    flat = ratio is not None and ratio >= 0.8 and (inc[-1] * inc[-2] > 0)
    if len(v) == 2:
        out["notes"].append("only two meshes: the trend (settling, linear, diverging) cannot be judged - add a third")
    if change < criterion:
        out["verdict"] = "CONVERGED"
        if flat:
            out["notes"].append(f"increments do not shrink ({', '.join(f'{d:+.4g}' for d in inc)}): the finest value is not the limit; "
                                f"candidate official value = zero-size extrapolation {out['linear0']:.4g}")
    else:
        out["verdict"] = "NOT CONVERGED"
        out["notes"].append("extrapolations of an unconverged series are not estimates of anything - do not quote them")
        if growing or (len(inc) >= 2 and abs(inc[-1]) >= abs(inc[0])):
            out["notes"].append("the value does not settle: likely a singularity (sharp re-entrant corner, knife-edge tip, point load / "
                                "point support) - not a material stress; fix the geometry or boundary condition, or evaluate away from it")
    if growing and out["verdict"] == "CONVERGED":
        out["notes"].append("the slope dv/dh grows on the last step: check for a singularity before accepting")
    return out


def report(name, unit, runs, criterion, official=None, decision=None):
    """The convergence record: status 'valid' (the record itself), verdict CONVERGED / NOT CONVERGED / INVALID, the series,
    the candidates and the official value (only with a cited decision of the user)."""
    v = verdict(runs, criterion)
    v.update(status="valid", feature=name, unit=unit, runs=sorted(runs, key=lambda r: -r["h"]))
    if official:
        if official not in v:
            v["official"] = None
            v["notes"].append(f"official rule '{official}' not available for this series")
        elif v["verdict"] != "CONVERGED":
            v["official"] = None
            v["notes"].append(f"no official value: series {v['verdict']}")
        else:
            v["official"] = dict(rule=official, value=v[official], decision=decision)
    else:
        v["official"] = None
        if v["verdict"] == "CONVERGED":
            v["notes"].append("official value not chosen: ask the user (finest / linear0 / richardson) and record it as a decision")
    return v


def study(solve, sizes, out, feature="peak", unit="", criterion=0.05):
    """Run solve(h) -> dict(value=, achieved_h=, n_region=) for each size not yet in `out`; the file (a convergence record,
    see report()) is rewritten after every solve, so a stopped study resumes where it stopped."""
    runs = json.load(open(out, encoding="utf-8"))["runs"] if os.path.exists(out) else []
    rec = report(feature, unit, runs, criterion) if runs else None
    for h in sizes:
        if h in {r["h"] for r in runs}:
            print(f"h {h}: already solved ({out})", flush=True)
            continue
        t0 = time.time()
        r = dict(solve(h))
        r.update(h=h, minutes=round((time.time() - t0) / 60, 1))
        runs.append(r)
        rec = report(feature, unit, runs, criterion)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=1)
        print(f"h {h}: {r['value']:.5g} {unit} ({r['minutes']} min) -> {rec['verdict']}", flush=True)
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("series", nargs="?", help="series JSON")
    ap.add_argument("--values", nargs="+", help="h:value pairs instead of a file")
    ap.add_argument("--feature", default="peak")
    ap.add_argument("--unit", default="")
    ap.add_argument("--criterion", type=float, default=0.05)
    ap.add_argument("--official", choices=RULES, help="record the official value rule the user decided")
    ap.add_argument("--decision", help="decision ID that chose the rule (e.g. D-012)")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.values:
        runs = [dict(h=float(x.split(":")[0]), value=float(x.split(":")[1])) for x in a.values]
        name, unit = a.feature, a.unit
    elif a.series:
        d = json.load(open(a.series, encoding="utf-8"))
        runs, name, unit = d["runs"], d.get("feature", a.feature), d.get("unit", a.unit)
    else:
        ap.error("give a series file or --values")
    v = report(name, unit, runs, a.criterion, a.official, a.decision)
    print(f"{name}: {v['verdict']}" + (f" (change between the two finest {v['change_two_finest']:.2%}, rule < {a.criterion:.1%})" if "change_two_finest" in v else ""))
    for k in ("finest", "linear0", "richardson"):
        if k in v:
            print(f"  {k:10s} {v[k]:.5g} {unit}" + ("" if v["verdict"] == "CONVERGED" or k == "finest" else "   (not meaningful: not converged)"))
    for n in v["notes"]:
        print("  note:", n)
    if v["official"]:
        print(f"  OFFICIAL ({v['official']['rule']}, {v['official']['decision'] or 'decision not cited'}): {v['official']['value']:.5g} {unit}")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(v, fh, indent=1)
    sys.exit(0 if v["verdict"] == "CONVERGED" else 2)


if __name__ == "__main__":
    main()
