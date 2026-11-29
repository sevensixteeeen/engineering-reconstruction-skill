# 03 Parametric code-CAD: one params file, cached builds, traceable dimensions

Contents: single source of truth · structure · caching · kernel habits · validation · case studies

## Single source of truth

- `src/<pkg>/params.py` holds every master dimension with unit, tag and note (template provided). Geometry, analysis,
  FE, drawings, BOM and report import it. **No dimension is typed twice** - `scripts/params_audit.py --src src/<pkg>`
  lists numeric literals that equal a parameter value (tool settings such as `tol=` keywords and function defaults are
  skipped); `--strict` makes them errors.
- Derived values are CALC parameters computed in the params file or in one named solver function that writes them back
  (e.g. a counterweight solve), never recomputed ad hoc in two places.
- A value changes only with a DECISIONS.md entry, in the same commit.
- Generate the parameter table for the report from `P.markdown()`; never maintain a second copy.

## Structure (top-down)

1. Layout / skeleton module: datums, frames, axes, pitch lines, kinematic positions (crank angle -> part placement) -
   all from params.
2. Analytical sizing (loads, kinematics, cycle / flow models) feeds CALC parameters.
3. Component modules build each part from the skeleton + params; each part is ONE valid solid with a part number.
4. Assembly: placements from the skeleton; the same placement functions drive the interference model and renders.
5. Exports: STEP + BREP per part, STL for meshes / renders, a summary JSON (volume, mass, bounding box per part).

Write the kinematics once (`placements(state)`), and use it in the interference checker, the renders and the drawings.
Two copies of the kinematics will disagree.

## Caching

Expensive solids (castings, heads, housings) go through `cache.cached(name, builder, files=[...])` (template): the BREP
cache key is a hash of params.py plus the listed source modules, so stale geometry is never reused, and older versions of
exactly that solid are deleted (matched by `<name>_<12 hex>.brep`, so `piston` never deletes `piston_pin_*`). Any change to
params.py or a listed module rebuilds the solid on the next call.

## Kernel habits (OpenCascade via build123d)

- Build complex parts from smaller pieces with **sequential, checked cuts** (`shape.is_valid`, one solid, volume within
  expectation after each cut). One huge fused tool fails, segfaults or silently produces garbage.
- Avoid exactly coincident or tangent faces between a tool and the part (equal radii, flush planes, a sphere joining two
  cylinders of the same radius): offset by ~0.05 mm. Tangency is degenerate for the kernel.
- After every change print volume and mass per part and compare with the previous build; a part that loses 3 cm3 without
  a decision has a failed cut.
- Steps far below the FE mesh size (those 0.05 mm offsets) produce zero-volume tetrahedra later; the FE mesher must drop
  and count them (05-fe-discipline.md).
- Do not trust a 2-D layout study for a 3-D clearance; the 3-D check is the evidence (04-verification-interference.md).

## Validation of the CAD

- Every part: one valid solid (`cad.check_solid`). Every assembly: instance count, total mass against the plausibility
  reference, envelope.
- Functional quantities measured ON THE CAD (compression ratio from the chamber volumes, swept volume, gear ratios,
  counterweight balance from CAD mass properties) - not only from the analytic formula that drew it.
- If an analytic formula and the CAD disagree, the CAD is the acceptance measure and the formula is checked
  (case study below).

## Case studies (worked example: the W16 reconstruction)

- **Booleans that failed.** Large fused tools for the cylinder head failed or segfaulted; the head was rebuilt as eight
  per-cylinder slabs with checked sequential cuts (D-029). Later a port-joining sphere tangent to both port cylinders made
  a fuse fail; spheres 0.05 mm smaller than the cylinders fixed it (D-039 item 8).
- **Analytic vs CAD.** The analytic piston-to-valve clearance gave -0.63 mm at full phaser advance, the CAD 1.342 mm. The
  analytic formula was wrong: it took the crown height under the valve centre, while the closest rim point lay 14.8 mm
  nearer the low edge of the inclined crown (2.15 mm lower). Corrected (D-042); the CAD check stayed the acceptance measure.
- **A calibration factor between analytic and CAD volume.** The compression ratio was set by a factor that maps the
  analytic chamber volume to the CAD volume, recalibrated after each geometry change (D-028, D-038, D-040, D-042). That is
  legitimate, but it makes "CR 9.000 on the CAD" an input, not a validation - see 06-sanity-rules.md.
- **Counterweights re-solved on the CAD.** Balancing from the analytic throw mass left residuals up to 0.35 kg mm per
  throw; solving on the CAD mass properties of each throw brought them below 0.007 (D-049). Measure the as-built model.
