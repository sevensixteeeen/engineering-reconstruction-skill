# 05 FE discipline: guards, supports, meshes, convergence, singularities

Contents: case structure · load and heat guards · supports and reactions per node · selections and thresholds · mesh
(sizes, quality, volume) · convergence with a stated rule · singularities and artefacts · boundary conditions are
decisions · memory · case studies

## Case structure

One function per case returns a record: method, inputs (with tags), mesh statistics, boundary conditions **as text**,
guards (every check with its numbers), results, hand checks, artefact labels, assumptions, limitations; stamped with the
input digest (`evidence.stamp`, input list from `inputs.py`). `fe_guards.run_cases` writes `<case>.json`, or
`<case>_FAILED.json` and exit 1 if anything raised (and moves an older result aside as `<case>.stale.json` so no report
can quote it; the next valid run removes both). The template `fe_case.py` is a runnable example of the core rules:
selection from geometry, area and assembled-force guards, mesh sizes / quality / volume, equilibrium, hand checks,
artefact labels, failed records, solver choice. The support-per-node, threshold and refinement guards are shown rejecting
planted faults in `python src/<pkg>/fe_guards.py --self-test`; a convergence study is `tools/convergence_study.py`.

Print each finished sub-case to the log as soon as it is solved, so a run stopped part-way keeps it - but write the
result file only at the end; a partial result file is worse than none.

## Load and heat guards (`scripts/fe_guards.py`)

Check twice: on the selections and assembled load vector BEFORE the solve (seconds), and on the solved quantities AFTER it.

- `check_force(applied, expected, rel_tol, side_tol)`: the force the solver ASSEMBLED (sum of the load vector per
  component) against the force intended - along it and across it. An unloaded or extra face shows up as both.
- `check_heat(applied, target)`: the heat the boundary condition APPLIES (flux x selected area). With convective (Robin)
  conditions the solved heat differs legitimately - that is a result, do not guard it with a tight limit.
- `check_energy_balance(in, out)`: steady thermal must close (1e-3 or better).
- `check_area(area, reference)`: a selected area against a recorded reference; when a geometry change explains a
  difference, re-measure and record the new reference with the decision.
- `check_mesh_volume(mesh, cad)`: catches a dropped region or a slice cut too narrow (linear tets under-fill curved faces
  by 1-3 %: scale pressures to the MESHED area so the applied force is exact).
- Which guard sees what: when the pressure is scaled to the meshed area of the selection, the force MAGNITUDE is exact by
  construction, so a dropped face shows only in the **area** guard - keep both. The force guard still catches wrong
  directions, side loads, wrong faces of the right area, sign errors and load-assembly bugs.
- `check_hand_calc(fe, hand)`: nominal stress away from notches, a deflection, a heat flow. A disagreement means loads,
  supports, units or selections are wrong.

## Supports: per-node reactions

- Every model: **equilibrium** - the support reaction resultant equals the applied load (`check_force(-reaction,
  applied, 1e-6, 1e-6)`, as in the template).
- A self-balanced load model (applied loads + balancing bearing pressures) held by a statically determinate 3-2-1 point
  support should carry only the mesh residual. **Check every support node** (`check_supports(points, reactions, load)`):
  the summed reaction cannot show a couple carried by two nodes (+R and -R cancel to zero). This guard is for point
  supports; a fully fixed face legitimately carries the whole load spread over its nodes.
- A point support or a point load is a stress singularity; never read a peak next to one (`flag_peak`).
- Fully fixed faces are stiffer than any real support and create their own peak at the face edge; label it.

## Selections and thresholds

- Select faces from the CAD and the parameters (face positions, normals, bounding boxes), never with a hard-coded number
  that a geometry parameter can reach. Derive bands from parameters: `band = pocket_depth + 0.5`.
- Keep `check_threshold_clear(threshold, {feature: value}, min_gap)` on every threshold that separates geometry: when a
  parameter changes to exactly the threshold, faces silently drop out of the selection.
- After selection, record the counts and areas of each face set in the record, and check that no facet lies where none
  should (e.g. below a groove top).

## Mesh

- **Set gmsh MeshSizeMin AND MeshSizeMax** (`gmsh_set_sizes`). gmsh clamps every local size request into that range; a
  minimum of h / 5 turns a requested 0.35 mm refinement into the minimum.
- **Prove refinement took effect**: record elements in the refined region and their mean edge length
  (`mean_edge_length`, `check_refinement`). The convergence tool marks a series INVALID if achieved sizes are off.
- Quality: report gamma min / mean and count elements below 0.1; drop zero-volume slivers (gamma <= 1e-6) and **report
  how many** - a count that jumps after a geometry change means look at the CAD.
- A slice model must contain the complete load path (a hoop ring, both bearings); a slice narrower than the feature it
  cuts gives meaningless results. Use symmetry planes only where the geometry and the load are symmetric.

## Convergence with a stated rule (`scripts/convergence_study.py`)

- Agree the rule with the user BEFORE the runs (e.g. "converged when the peak in the refined region changes by < 5 %
  between the two finest meshes") and record it as a decision.
- Refine locally (balls around the peaks of the standard mesh), at least three levels (e.g. 0.7 / 0.5 / 0.35 mm on top of
  a 1.0 mm standard mesh); the tool is resumable and writes after every solve.
- Look at the trend, not only the last step. The tool judges the slope dv/dh: if the value is still a straight line in h
  (slope not shrinking), the finest value is not the limit even when the rule passes, and it offers the zero-size linear
  extrapolation of the two finest meshes. If the slope grows, suspect a singularity.
- **The official value is a decision of the user** (finest, linear extrapolation or Richardson): the tool never picks
  one; record the rule (`--official linear0 --decision D-0xx`).
- The convergence record (`--out`, or the file `study()` writes) has `status: "valid"` and `verdict: CONVERGED / NOT
  CONVERGED / INVALID`; the report loads it with `load(path, ROOT, inputs.FE, require_converged="verdict")`, or, when an
  FE record embeds it as `convergence`, with `require_converged="convergence.verdict"`.
- The standard (production) mesh of the regeneration usually reads low; state by how much against the official value.

## Singularities and artefacts

A peak that grows without bound under refinement is not a stress. Typical causes: re-entrant sharp corners (unradiused in
concept CAD), knife-edge or zero-angle tips (a groove whose edge is tangent to the surface), point supports and point
loads, the edge of a fully fixed face, the edge of a uniform pressure patch. Then:

1. label it (`flag_peak` hazards list; "mesh-dependent, artefact") in the record and the report;
2. do not base a fatigue or yield verdict on it;
3. fix the cause (real radius, distributed support) or evaluate at a distance / on a converged neighbour region;
4. if the geometry is left to detail design, list it as an open item.

## Boundary conditions are decisions

Write the BCs into the record as text and into DECISIONS.md when they matter: clamped vs simply supported, which faces
carry the bearing reaction, how a pin load is distributed. State which way the model errs ("stiffer than reality ->
under-predicts the bending at the fillet"). Check that claim: it is easy to get backwards.

## Memory

Measured peaks (scikit-fem, P2 tetrahedra, laptop): direct sparse solve about 3.5 GB at 21k tets / 109k dof and about
10 GB at ~400k dof; PCG with a diagonal preconditioner about 1 GB at 10k tets; assembling the stiffness in blocks of
elements cuts the assembly peak further. **Size the mesh and the solver BEFORE the run** from such figures (the template's
`solve_system(..., solver="pcg")`), then measure the real peak (`regen_runner` records it per stage) and set the stage's
`max_gb` from it - `min_free_gb` only checks the start (07-heavy-jobs.md).

## Case studies (worked example: the W16 reconstruction)

- **The 2.2 mm threshold.** The piston FE selected the chamber-side faces (gas pressure and gas-side heat) with a fixed
  band of 2.2 mm below the crown plane. A design change deepened the valve pockets to exactly 2.200 mm. The pocket floors
  (864 facets, 1,984 mm2, a third of the crown) fell outside the `< 2.2` test and carried neither pressure nor heat: 58.4 kN
  + 5.27 kN sideways instead of 78.4 kN, 3.7 instead of 5.4 kW. The side load went into the point support, which produced
  a 640 MPa "peak" 2.3 mm from a support node. Fix (D-043): band = pocket depth + 0.5 mm measured normal to the crown;
  guards before the solve (force +-3 %, side 1 %, heat +-3 %, areas +-5 % against a reference, no facet on the ring groove)
  and after it. On the bad selection they report force -25.5 %, side 6.7 %, heat -34.9 %.
- **The 35 / 65 support split.** The crankshaft throw was loaded by the pin force and held by bearing-reaction pressures on
  two journal lands, balanced exactly, plus a 3-2-1 support for the residual. A coding error (`r = x.copy(); r[0] = 0` did
  not zero the axial component of scikit-fem's DiscreteField) weighted each land by r / sqrt(x^2 + r^2): the lands carried
  35 / 65 % instead of 50 / 50. The total force stayed exact, so the support carried the difference as a couple of about
  9.4 kN per end node; the only check, the summed reaction (<= 6e-10 %), cannot see a couple. The overall peak, 959 MPa,
  sat on a support node. Fix (D-050 item 9): build the radial vector without assigning into the field; per-node guard
  (<= 1 % of the load per node; after the fix <= 0.21 %). Corrected peaks were 8-12 % lower; the official groove factor
  went 2.69 -> 3.03. The pre-fix records were kept as `*_before_fix` evidence.
- **The clamped refinement.** The first "0.7 / 0.5 / 0.35 mm" refinement runs were all 1.0 mm meshes: MeshSizeMin was
  h / 5 = 1.0 mm and gmsh clamped every finer request. The tool now sets MeshSizeMin to the finest size and records tets in
  the ball and their mean edge (900 / 2,502 / 7,415 tets, 0.87 / 0.62 / 0.43 mm) (D-048).
- **A crack-like groove.** A relief groove modelled as the fillet region mirrored into the web ended in a zero-angle tip:
  223 and 296 MPa on two meshes of the same size. Replaced by a true semicircular groove (D-048), which converged.
- **Increments that do not shrink.** A fillet series of +15.8 / +15.2 / +16.2 MPa per step passed the 5 % rule (4.4 %)
  but was still rising linearly; the user chose the zero-size extrapolation as the official value (D-050), 407 MPa against
  368 MPa on the finest mesh. The standard 1.0 mm mesh read 21-22 % below the official values.
- **Supports as a decision.** Clamping both main journals of a crank throw slice kept most of the bending moment out of
  the webs; the record claimed the clamp over-predicted the fillet stress. It under-predicted: simply supported on its two
  bearings (the classification-society model) the groove factor went from 5.34 to 2.83. Recorded as D-050 item 2 at the
  user's request, with the reasoning for which model is nearer reality.
- **Unradiused corner.** The piston peak sat at a corner the concept CAD leaves sharp: 164 MPa coarse, 177 MPa fine.
  Labelled mesh-dependent, listed as a detail-design item; no fatigue statement made on it.
- **A slice too narrow / a heat set too small.** A 73 mm block slice of an 86 mm bore had no complete hoop ring and gave
  a 95 mm deflection; the head slice first applied 37 % of the chamber heat. The energy-balance guard found the second;
  both were corrected (D-033).
- **Zero-volume slivers.** 0.05 mm steps in the CAD gave 25 zero-volume tets of 57,185 that made the thermal matrix
  singular; they are now dropped and counted in every record (D-039).
