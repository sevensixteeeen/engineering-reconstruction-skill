# 04 Verification: static and kinematic interference, clearances, completeness

Contents: what to check · the checker · states (extremes, fine steps) · expected contacts · completeness · targeted
checks · case studies

## What to check

1. **Static, ALL pairs**: every instance against every instance whose bounding box overlaps (candidate pairs). Not a
   hand-picked list - the clashes you did not think of are the ones that matter.
2. **Kinematic**: every pair involving a moving part, at every state of the motion.
3. **Minimum clearances (watches)**: exact distances for pairs that must keep a margin (piston to valve, roller to cam
   flank, rod to jet, chain to guide) in every state.
4. **Expected contacts**: the intended touches and fits, each with a reason and, where it is a fit, a maximum overlap.

## The checker (`scripts/interference_check.py`)

Copy to `tools/`. The project provides a model module (`templates/project/src/__PACKAGE__/model.py`):
`parts(state)`, `STATIC_STATE`, `STATES`, `MOVING`, `EXPECTED`, `WATCH`.

```
python tools/interference_check.py --self-test                         # proves the classifier on planted boxes
python tools/interference_check.py mypkg.model --static --kinematic --workers 2 \
    --out 06_ASSEMBLIES/interference_report.json --stamp-inputs-from mypkg.inputs:GEOMETRY
```

Classification per pair: boolean common -> volume > tol = clash; small = contact; empty or failed common -> exact distance;
distance ~0 -> clipped check (both solids cut to their bounding-box overlap, then common and fuse residual of the small
pieces, with a noise limit proportional to the pieces). build123d returns an empty result both when solids only touch
and, in some cases, when the OCC common fails without raising, so "empty" alone never proves "clear".

## States: extremes and fine steps

- A **coarse sweep of the whole cycle** (e.g. 30 or 60 deg over 720 deg for a four-stroke engine, whose cam and valve
  events repeat every two turns; 360 deg for crank-only or two-stroke motion - pass `period` to the template's `sweep`).
- **Fine steps near every event** where parts come close: TDC, valve opening and closing ramps, end stops, gear-mesh entry,
  maximum lift. A 60 deg sweep samples a 2 deg contact window with probability ~3 %.
- **Every extreme setting** of anything adjustable or toleranced: cam-phaser limits (advance AND retard), actuator end
  positions, end float at both ends, thermal growth, tolerance stack-ups. The mid setting proves nothing about the limits.
- Parts that deform with the motion must be modelled in their state (a valve spring compressed to the lift at that angle);
  otherwise the checker reports its own artefacts.
- For clearance-critical pairs, refine the angle around the minimum until the value stops changing at the precision you
  report (0.5 deg, then 0.1 deg) and record the resolution with the value.

`model.sweep(period, coarse, fine=[(centre, half_width, step)], settings=[{...}, ...])` in the template builds such state
lists.

## Expected contacts

`EXPECTED = [(regex_a, regex_b, reason[, max_overlap_mm3[, min_overlap_mm3]])]`. Each rule is a claim: "this contact is
intended". Keep rules narrow (part-number patterns, not `.*` against everything); give fits a maximum overlap so a real
clash at a fit still shows, and press fits a minimum overlap so a fit that came out loose (bore larger than the pin)
shows as `fit_missing`; read the "rules that matched nothing" list after every run - a stale rule is harmless today and
hides a real clash after a rename.

## Completeness: fail loudly

- **No time budgets.** A worker that runs out of time and reports what it has produced a partial result that looks
  complete. The checker has none; if you add one, an incomplete worker must exit non-zero.
- The report carries `meta.complete` and `meta.problems`; the process exits **3** when any worker failed, any pair was not
  decided (error), the shares do not add up to the candidates, or a kinematic state is missing.
- Always print and record **checked vs candidate pair counts** ("7,557 of 7,557 static pairs decided"); the report stage
  marks the row UNVERIFIED (and quotes no numbers from it) when the result is incomplete.
- Stamp the report with the geometry inputs (`--stamp-inputs-from <pkg>.inputs:GEOMETRY`); after any geometry change the
  report rejects the old result as stale. Missing input files stop the stamp (a wrong working folder must not give a
  plausible digest).
- Workers rebuild the model, so RAM is about workers x one build (07-heavy-jobs.md); measure one build first.

## Targeted checks

`--only REGEX` checks only pairs involving the changed parts: minutes instead of hours, ideal to verify a local fix. It
is **not acceptance evidence** - the report marks it UNVERIFIED - and the full run must follow before a release.

## Case studies (worked example: the W16 reconstruction)

- **The 14-hour run that skipped 30 %.** A full regeneration ran the interference stage with 2 static + 1 kinematic
  workers (the kinematic sweep alone took 14.4 h). Static worker 0 hit an old default time budget of 2,700 s after 1,550 of
  its 3,779 pairs and exited 0: 2,229 of 7,557 pairs (29.5 %) were never checked, while the report said "static all-pairs"
  and "no valve-train clashes" - the unchecked pairs included 44 spring / support-element and 31 spring / retainer pairs.
  Fix (D-044): no default budget, non-zero exit for an incomplete worker, `meta.complete`, a recheck of only the
  unchecked pairs (4 min), and a report that says the check is incomplete (UNVERIFIED in this skill's status words).
- **"Boolean errors" that were contacts.** 93 pairs were reported as errors because the common came back empty; the
  clipped-solid check showed all 93 were face contacts at zero distance (support elements in their bores, bearing caps,
  flanges). A first fallback using the fuse of the unclipped solids gave +-35 mm3 of pure volume noise on a 7-litre head.
- **Extremes not checked.** Piston-to-valve had been checked at the mid phaser position only. At full intake advance the
  CAD minimum was 1.34 mm against a 1.5 mm criterion (3.73 mm at mid phaser) (D-041); deeper valve pockets fixed it
  (1.89 mm, D-042).
- **Coarse sampling missed most of a problem.** A 60 deg kinematic sweep found one valve shaving its seat pocket (0.67
  mm3 at 420 deg). A lift sweep in 0.1 mm steps showed both intake valve types overlapping between 1.6 and 2.8 mm lift.
- **A checker artefact.** Valve springs held at their 0-deg length ran into the fingers of open valves (77 mm3); the
  sweep now compresses each spring to the lift at that angle (D-039 item 9).
- **2-D study vs 3-D check.** A 2-D transverse clearance study missed a 2.5 mm axial offset between valve planes; the
  3-D check found the spring of every far-row valve intersecting a neighbouring support element - 32 places (D-031).
- **A stale check.** A redesigned oil jet was struck by the connecting rod (63 mm3) - the last interference run predated
  the redesign. Every geometry change makes the previous run stale; the report rejects it via `--stamp-inputs`.
