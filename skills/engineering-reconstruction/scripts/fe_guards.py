"""FE guard helpers: checks that make a finite-element case FAIL LOUDLY instead of reporting a wrong load model.  Solver
independent (numpy only); use them around gmsh / scikit-fem / CalculiX / any solver.

Copy into the project (e.g. src/<pkg>/fe_guards.py) and call the checks twice per case: on the load / BC selections
BEFORE the solve (seconds instead of an hour) and on the assembled / solved quantities AFTER it.

    from fe_guards import (FECheckError, check_force, check_heat, check_area, check_threshold_clear, check_supports,
                           gmsh_set_sizes, check_refinement, mesh_quality, flag_peak, run_cases)

    check_threshold_clear(band_mm, {"pocket_depth": P.pocket_depth, "groove_top": z_groove}, min_gap=0.3)  # before selecting
    check_force(F_applied, F_expected, rel_tol=0.03, side_tol=0.01, label="gas load")                     # before the solve
    check_supports(support_xyz, support_reactions, load=F, node_max_frac=0.01)                              # after the solve

run_cases({"rod": case_rod, ...}, out_dir) runs the requested cases; a case that raises writes <case>_FAILED.json (no
result), moves an older <case>.json aside as <case>.stale.json so no report can quote it, and the process exits 1.

    python fe_guards.py --self-test      # each guard is shown rejecting a planted fault
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback

import numpy as np


class FECheckError(RuntimeError):
    """A load-model / mesh guard failed: the case must not be reported as a result."""


def _pct(x):
    """A limit as a percentage with the digits it needs: 0.03 -> '3%', 0.005 -> '0.5%', 1e-6 -> '0.0001%'."""
    return f"{x * 100:.3g}%"


def _fail(bad, label):
    if bad:
        raise FECheckError(f"{label}: " + "; ".join(bad))


# ------------------------------------------------------------------------------------------------ loads and heat
def check_force(applied, expected, rel_tol=0.03, side_tol=0.01, label="load"):
    """applied, expected: force vectors (N).  Fails if the component along `expected` is more than rel_tol off, or the
    component across it exceeds side_tol of |expected| (an unloaded or wrongly selected face shows up as both).
    Use the force the solver actually assembled (e.g. the sum of the load vector), not the value you meant to apply."""
    f, e = np.asarray(applied, float), np.asarray(expected, float)
    em = float(np.linalg.norm(e))
    along = float(f @ e) / em
    side = float(np.linalg.norm(f - along * e / em))
    chk = dict(applied_N=f.tolist(), expected_N=e.tolist(), along_dev=along / em - 1.0, side_frac=side / em,
               rel_tol=rel_tol, side_tol=side_tol)
    bad = []
    if abs(chk["along_dev"]) > rel_tol:
        bad.append(f"applied {along:.1f} N along the expected direction vs {em:.1f} N ({chk['along_dev']:+.1%}, limit {_pct(rel_tol)})")
    if chk["side_frac"] > side_tol:
        bad.append(f"side component {side:.1f} N = {chk['side_frac']:.2%} of the load (limit {_pct(side_tol)})")
    _fail(bad, label)
    return chk


def check_heat(applied_W, target_W, rel_tol=0.03, label="heat input"):
    """The heat the boundary condition applies (flux x selected area) against the heat it should apply.  Check the
    APPLIED heat: with convective (Robin) conditions the solved heat legitimately differs - that is a result."""
    dev = applied_W / target_W - 1.0
    _fail([f"{applied_W:.1f} W vs {target_W:.1f} W ({dev:+.1%}, limit {_pct(rel_tol)})"] if abs(dev) > rel_tol else [], label)
    return dict(applied_W=applied_W, target_W=target_W, dev=dev, rel_tol=rel_tol)


def check_energy_balance(heat_in_W, heat_out_W, rel_tol=1e-3, label="energy balance"):
    """Steady thermal: heat in + heat out (signed, out negative) must close.  A slice that receives only part of its heat
    (wrong face set) fails here."""
    err = (heat_in_W + heat_out_W) / heat_in_W
    _fail([f"in {heat_in_W:.1f} W, out {heat_out_W:.1f} W, error {err:+.3%} (limit {_pct(rel_tol)})"] if abs(err) > rel_tol else [], label)
    return dict(heat_in_W=heat_in_W, heat_out_W=heat_out_W, error=err)


def check_area(area_mm2, ref_mm2, rel_tol=0.05, ref_note="", label="loaded area"):
    """A selected (loaded / heated) area against a recorded reference.  A geometry change that explains a difference must
    be re-measured and recorded with the reference - the guard is what makes you notice."""
    dev = area_mm2 / ref_mm2 - 1.0
    _fail([f"{area_mm2:.1f} mm2 vs reference {ref_mm2:.1f} mm2 ({dev:+.1%}; {ref_note or 'geometry change? re-measure and record'})"]
          if abs(dev) > rel_tol else [], label)
    return dict(area_mm2=area_mm2, ref_mm2=ref_mm2, dev=dev)


def check_threshold_clear(threshold, features, min_gap, label="selection threshold"):
    """A hard-coded selection threshold (a depth band, a radius, a z level) must not sit on a geometry dimension: when a
    parameter changes to exactly the threshold value, faces silently drop out of the selection.  features: {name: value}
    of every geometry dimension the threshold separates.  Better still, derive the threshold from the parameters
    (threshold = pocket_depth + margin) and keep this check."""
    bad = [f"{name} = {v:g} is within {min_gap:g} of the threshold {threshold:g}" for name, v in features.items()
           if abs(v - threshold) < min_gap]
    _fail(bad, label)
    return dict(threshold=threshold, features=features, min_gap=min_gap)


# ---------------------------------------------------------------------------------------------------- supports
def support_summary(points_xyz, reactions):
    """points_xyz (n, 3), reactions (n, 3) at the support nodes (zeros for free components).  Returns per-node norms, the
    resultant and the resultant moment about the support centroid."""
    x, r = np.asarray(points_xyz, float).reshape(-1, 3), np.asarray(reactions, float).reshape(-1, 3)
    c = x.mean(axis=0)
    per = np.linalg.norm(r, axis=1)
    return dict(per_node_N=per.tolist(), node_max_N=float(per.max()) if len(per) else 0.0, resultant_N=r.sum(axis=0).tolist(),
                moment_Nmm=np.cross(x - c, r).sum(axis=0).tolist(), centroid=c.tolist())


def check_supports(points_xyz, reactions, load, node_max_frac=0.01, sum_max_frac=0.01, label="support reactions"):
    """For a self-balanced load model held by a statically determinate (3-2-1) support that should carry only the mesh
    residual.  Check PER NODE: the summed reaction cannot show a couple carried by two nodes (+R and -R cancel) - a load
    split 35 / 65 instead of 50 / 50 between two bearings gave a summed reaction of 6e-10 % and a 9.4 kN couple."""
    s = support_summary(points_xyz, reactions)
    s.update(node_max_frac=s["node_max_N"] / load, resultant_frac=float(np.linalg.norm(s["resultant_N"])) / load)
    bad = []
    if s["node_max_frac"] > node_max_frac:
        bad.append(f"a support node carries {s['node_max_N']:.1f} N = {s['node_max_frac']:.2%} of the load (limit {_pct(node_max_frac)})")
    if s["resultant_frac"] > sum_max_frac:
        bad.append(f"summed reaction {s['resultant_frac']:.2%} of the load (limit {_pct(sum_max_frac)})")
    _fail(bad, label)
    return s


# -------------------------------------------------------------------------------------------------------- mesh
def gmsh_set_sizes(gmsh, h_max, h_min):
    """Set BOTH size limits.  gmsh clamps every local size request to [MeshSizeMin, MeshSizeMax]: a default minimum of
    h / 5 = 1.0 mm silently turned requested 0.7 / 0.5 / 0.35 mm refinements into 1.0 mm meshes."""
    gmsh.option.setNumber("Mesh.MeshSizeMax", float(h_max))
    gmsh.option.setNumber("Mesh.MeshSizeMin", float(h_min))
    return dict(h_max=h_max, h_min=h_min)


def check_mesh_volume(mesh_mm3, cad_mm3, rel_tol=0.03, label="mesh volume"):
    """The meshed volume against the CAD volume: a region the mesher dropped, or a slice cut too narrow, shows up here.
    Straight-sided tetrahedra under-fill curved faces (a 6 mm mesh of a 30 mm cylinder: -2.0 %), so the default limit is
    3 %; a dropped region is usually far more.  Tighten it for fine meshes rather than loosening it for coarse ones."""
    dev = mesh_mm3 / cad_mm3 - 1.0
    _fail([f"mesh {mesh_mm3:.1f} mm3 vs CAD {cad_mm3:.1f} mm3 ({dev:+.2%}, limit {_pct(rel_tol)})"] if abs(dev) > rel_tol else [], label)
    return dict(mesh_mm3=mesh_mm3, cad_mm3=cad_mm3, dev=dev)


def check_hand_calc(fe_value, hand_value, rel_tol=0.05, label="hand calculation"):
    """FE against a hand calculation where one exists (nominal stress away from notches, a deflection, a heat flow).  A
    disagreement means loads, supports, units or the selection are wrong - not that the hand calculation is too simple."""
    dev = fe_value / hand_value - 1.0
    _fail([f"FE {fe_value:.4g} vs hand {hand_value:.4g} ({dev:+.1%}, limit {_pct(rel_tol)}) - check loads, supports, units"]
          if abs(dev) > rel_tol else [], label)
    return dict(fe=fe_value, hand=hand_value, dev=dev)


def mean_edge_length(p, t, elements=None):
    """Mean edge length of tetrahedra.  p (3, n_nodes), t (4, n_elements) - the scikit-fem MeshTet layout."""
    p, t = np.asarray(p), np.asarray(t)
    if elements is not None:
        t = t[:, elements]
    edges = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    return float(np.mean([np.linalg.norm(p[:, t[i]] - p[:, t[j]], axis=0).mean() for i, j in edges]))


def check_refinement(requested_h, achieved_mean_edge, n_elements, factor=1.5, min_elements=50, label="local refinement"):
    """Proof that a refinement took effect: elements in the refined region and their mean edge length must be recorded.
    (A tet's mean edge is ~1.0-1.2 x the nominal size; > factor x requested means the size request was clamped.)"""
    bad = []
    if achieved_mean_edge > factor * requested_h:
        bad.append(f"mean edge {achieved_mean_edge:.3f} mm for a requested {requested_h:.3f} mm - size clamped? set MeshSizeMin")
    if n_elements < min_elements:
        bad.append(f"only {n_elements} elements in the refined region")
    _fail(bad, label)
    return dict(requested_h=requested_h, achieved_mean_edge=achieved_mean_edge, n_elements=n_elements)


def mesh_quality(gamma, drop_below=1e-6, warn_below=0.1):
    """Quality statistics (gmsh 'gamma').  Zero-volume slivers (gamma ~ 0, from CAD steps far below the mesh size) make the
    matrices singular; drop them and REPORT how many - a count that jumps after a geometry change means look at the CAD."""
    g = np.asarray(gamma, float)
    keep = g > drop_below
    return keep, dict(elements=int(g.size), dropped=int((~keep).sum()), gamma_min_kept=float(g[keep].min()) if keep.any() else None,
                      gamma_mean=float(g.mean()), below_warn=int((g[keep] < warn_below).sum()), drop_below=drop_below, warn_below=warn_below)


def flag_peak(peak_xyz, hazards):
    """Label a peak that sits at a modelling singularity.  hazards: [(label, xyz, radius_mm)] - point supports, point loads,
    load-patch edges, unradiused re-entrant corners, knife-edge contacts.  A peak there is an artefact, not a stress."""
    p = np.asarray(peak_xyz, float)
    return [f"peak within {r:g} mm of {lab}: artefact, not a material stress" for lab, xyz, r in hazards
            if float(np.linalg.norm(p - np.asarray(xyz, float))) <= r]


# ---------------------------------------------------------------------------------------------------- case runner
def run_cases(cases, out_dir, names=None, inputs_digest=None):
    """Run FE cases by name.  Each case function returns a JSON-serialisable record (inputs, mesh, BCs as text, guards,
    results, limitations).  On success: <case>.json (with status 'valid'), any <case>_FAILED.json removed.  On any
    exception: <case>_FAILED.json, an older <case>.json renamed to <case>.stale.json, and exit code 1 at the end.  The
    next valid run removes both.  The template .gitignore ignores *.stale.json; a _FAILED record is the current truth
    and is committed like a result."""
    os.makedirs(out_dir, exist_ok=True)
    failed = []
    for name in names or list(cases):
        t0 = time.time()
        ok_path, bad_path = os.path.join(out_dir, name + ".json"), os.path.join(out_dir, name + "_FAILED.json")
        try:
            rec = cases[name]()
            rec = dict(rec, case=name, status="valid", seconds=round(time.time() - t0, 1))
            if inputs_digest:
                rec["inputs_digest"] = inputs_digest
            with open(ok_path, "w", encoding="utf-8") as fh:
                json.dump(rec, fh, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
            for old in (bad_path, os.path.join(out_dir, name + ".stale.json")):   # superseded by this valid run
                if os.path.exists(old):
                    os.remove(old)
            print(f"{name}: valid ({rec['seconds']} s)", flush=True)
        except Exception as e:
            traceback.print_exc()
            if os.path.exists(ok_path):
                os.replace(ok_path, os.path.join(out_dir, name + ".stale.json"))
            with open(bad_path, "w", encoding="utf-8") as fh:
                json.dump(dict(case=name, status="FAILED - not a result", guard=isinstance(e, FECheckError), error=repr(e)[:600],
                               when=time.strftime("%Y-%m-%d %H:%M:%S")), fh, indent=1)
            print(f"{name}: FAILED - {e}", flush=True)
            failed.append(name)
    if failed:
        print(f"FAILED cases: {failed}", file=sys.stderr, flush=True)
        sys.exit(1)


# -------------------------------------------------------------------------------------------------------- self-test
def _expect_fail(fn, *a, **k):
    try:
        fn(*a, **k)
    except FECheckError as e:
        return str(e)
    raise AssertionError(f"{fn.__name__} accepted a planted fault")


def self_test():
    msgs = [
        _expect_fail(check_force, [0, -5274, -58439], [0, 0, -78420], label="third of the crown unloaded"),
        _expect_fail(check_supports, [[0, 0, 0], [300, 0, 0], [300, 10, 0]],
                     [[0, 0, 9400], [0, 0, -9400], [0, 0, 0]], load=78000.0, label="couple hidden by a zero sum"),
        _expect_fail(check_threshold_clear, 2.2, {"pocket_depth": 2.2}, min_gap=0.3, label="band equals pocket depth"),
        _expect_fail(check_refinement, 0.35, 1.02, 900, label="clamped refinement"),
        _expect_fail(check_heat, 3710.0, 5360.0, label="heat on a partial face set"),
        _expect_fail(check_energy_balance, 6083.0, -2250.0, label="slice receives 37 % of its heat"),
    ]
    check_force([0, 0, -76817], [0, 0, -78420])           # -2.0 %: inside 3 %
    check_supports([[0, 0, 0], [1, 0, 0]], [[0, 0, 1e-3], [0, 0, -1e-3]], load=78000.0)
    assert flag_peak([-154.1, 2.1, -1.0], [("3-2-1 support node A", [-154.0, 2.0, -1.0], 3.0)])
    for m in msgs:
        print("rejected:", m)
    print("SELF-TEST PASSED")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        print(__doc__)
