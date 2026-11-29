---
name: engineering-reconstruction
description: Builds honest, engineering-grade digital reconstructions of real mechanical systems (engines, gearboxes, pumps, compressors, turbochargers, transmissions, mechanisms) from public data on an ordinary PC, with parametric code-CAD (build123d), all-pairs and kinematic interference checks, analytical models and guarded FE (gmsh + scikit-fem) with mesh convergence, a regeneration pipeline sized for limited RAM, evidence-checked reports and a safe GitHub publish. Use it whenever the user wants to reconstruct, reverse-engineer, re-create in CAD, model or analyse an existing machine or component from published information, set up such a project, check interference or clearances over a motion, run or review FE stress / thermal results, run long CAD / FE jobs on a laptop, write the engineering report, or publish the project - even if they only say "model this engine in CAD" or "is my crank FE right?".
license: MIT
---

# Engineering reconstruction

A method for turning public information about a real machine into a parametric CAD model, checks and analyses that a
reviewer can trust - and for saying clearly where the evidence ends. It was distilled from a full concept-level engine
reconstruction (the W16 worked example in the README); every rule below exists because breaking it once cost hours or
produced a wrong result that looked right.

Four ideas carry everything:

1. **Evidence over prose.** A result exists only if a script produced it, its record is complete and current, and its
   checks passed. Otherwise it is OPEN - never an old number, never a guess.
2. **One source of truth.** Every dimension lives once, in `params.py`, with a provenance tag (PUB / SEC / CALC / EST).
3. **Fail loudly.** Every tool that can return a partial or wrong result has a guard that stops it instead.
4. **The user decides.** Material choices are presented as numbered options with a recommendation, and recorded with
   the user's words. Nothing is recorded as decided that the user did not decide.

## Where the files are

This skill's folder (`${CLAUDE_SKILL_DIR}`; for a manual install, the folder that holds this file) contains:

- `scripts/` - generic tools. **Copy them into the user's project** (`new_project.py` does it) and adapt them there;
  never run project work from the plugin cache, which is replaced on update.
- `templates/project/` - folder skeleton, control documents, a runnable example chain.
- `references/` - one file per topic, with case studies. Read the file for the stage you are in (index at the end).

## Workflow

Work through the stages in order; update `00_PROJECT_CONTROL/PROGRESS.md` after each step (done / verified / not
verified / next / waiting for the user) and commit at each milestone.

**0. Set up** (`references/01-project-setup.md`, `07-heavy-jobs.md`)
- Survey the machine: Python, CAD kernel wheels, FE tools, RAM total and free, GPU, disk, network. Write the honest scope
  limits into `EXECUTION_STRATEGY.md` (e.g. "no CFD", "linear FE only").
- Create the project, set up the environment, then check that the example chain runs (about a minute) before replacing it:
  ```
  python "${CLAUDE_SKILL_DIR}/scripts/new_project.py" <target> --name "<name>" --system "<what is reconstructed>" --package <pkg> --git
  python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.in   # or reuse an env that has the packages
  .venv/Scripts/python -m pip freeze > requirements.txt                            # pin; commit both
  .venv/Scripts/python tools/regen_runner.py stages.json   # example chain: audit, CAD, interference, FE with guards, report
  ```
  (`.venv/bin/python` on Linux / macOS.) Python 3.12 has wheels for the CAD kernel; very new Pythons may not.
- Git: `--git` initialises a standalone project. In a monorepo use an own branch and scoped commits
  (`git commit -- <folder>`), and leave other staged work alone (08).

**1. Research and reference specification** (`02-data-provenance.md`)
- Sources into `01_RESEARCH/RESEARCH_LOG.md` with confidence A / B / C; conflicts and "searched, not found" listed.
- Cite, never copy third-party documents into git. Never invent proprietary data: estimate (EST) with a reason.

**2. Requirements** (`01-project-setup.md`)
- Trace table from the brief; acceptance criteria agreed with the user. Statuses only COMPLETE / PARTIAL / UNVERIFIED /
  NOT ASSESSABLE / OPEN, generated from the records.

**3. Parameters, layout, analytical sizing** (`03-parametric-cad.md`, `06-sanity-rules.md`)
- `params.py` first; `python tools/params_audit.py <pkg>.params --src src/<pkg>` must pass.
- Kinematics written once (placements per state) and reused by checks, renders and drawings.
- Flag calibrations to published targets as such - agreement with a target you tuned to is not validation.

**4. Component CAD** (`03-parametric-cad.md`)
- Every part one valid solid; expensive solids through the hash-keyed cache; sequential checked cuts; no exactly
  tangent tool faces. Measure functional quantities on the CAD.

**5. Assembly and interference** (`04-verification-interference.md`)
- Static ALL-pairs + kinematic sweep with fine steps near events AND every extreme setting (phaser limits, end float).
- Expected contacts as narrow, reasoned rules; clearance watches for critical pairs.
- The checker must report complete = true with decided = candidate pairs; otherwise the result is UNVERIFIED.
  ```
  python tools/interference_check.py --self-test
  python tools/interference_check.py <pkg>.model --static --kinematic --workers N --out 06_ASSEMBLIES/interference_report.json --stamp-inputs-from <pkg>.inputs:GEOMETRY
  ```
- Input lists (what each result depends on) live once, in `src/<pkg>/inputs.py`; stamping and the report both use them.

**6. FE and thermal** (`05-fe-discipline.md`)
- Guards before and after every solve: selected areas, assembled force / heat against the intended values, mesh volume,
  equilibrium (support reaction = applied load), a hand calculation where one exists; with a statically determinate
  point support of a self-balanced load model, **every support node's reaction**, not just their sum. Thresholds
  derived from parameters.
- Size the mesh and the solver to the free RAM before the run (direct P2 solve: ~3.5 GB at 21k tets; PCG ~1 GB at 10k).
- gmsh MeshSizeMin AND MeshSizeMax set; refinement proven by element counts and edge lengths.
- Convergence with a rule agreed beforehand; extrapolate when the slope does not shrink; the official value is the
  user's decision (`python tools/convergence_study.py ...`).
- Label singular peaks (sharp corners, point supports, clamped edges) as artefacts; boundary conditions are decisions.

**7. Sanity review** (`06-sanity-rules.md`)
- If a check fails a known-working production part, the check is wrong -> NOT ASSESSABLE, with the data that would decide.
- Hot material data where it is hot; circular validations flagged; orders of magnitude against published ranges.

**8. Long runs** (`07-heavy-jobs.md`)
- "Long" = expected over ~10 minutes, or needing more than half the free RAM. Smoke tests and short stages you run
  yourself; long ones you hand to the user as a command for their own terminal (duration, RAM, what to check after).
- Measure peak RAM per stage (`regen_logs/history.jsonl`), set `min_free_gb` and `max_gb` per stage, budget workers from
  the peaks, one heavy job at a time, sleep off, unbuffered logs; the runner stops at the first failure; partial
  regeneration with `--from` / a dedicated stages file.

**9. Report** (`09-reporting.md`)
- Generated from the records only, via `evidence.py`: missing / failed / incomplete / unconverged / stale -> "not
  evaluated - OPEN (reason)"; status words from `status_of()` (incomplete / unconverged -> UNVERIFIED). The report stage
  also writes the acceptance table into the requirements file. Every result with assumptions, method, limitations,
  evidence file. Bad news in the summary.

**10. Publish** (`08-git-publishing.md`)
- Commit and tag first. The licence is the user's decision (add LICENSE before the first publish).
  `python tools/publish_split.py publish.json` (dry run) must print "verification passed"; show the summary and
  **ask before `--push`** (and again before `--create public` or `--force`).

**Optional: videos** (`11-video-renders.md`) - preview first, approval, then 1080p.

## When the user cannot be asked

In unattended or headless work, material choices still are not yours to make final. Pick the conservative option, record
it as "provisional - EST, pending the user's decision (D-xxx open)", keep the alternatives with their numbers in the
entry, mark dependent criteria and results as provisional in the report, and list them first in the hand-over. Never
push, publish, delete or start a multi-hour job without the user.

## Rules that are easy to break (and what breaking them cost)

| Rule | Why (worked example) |
|---|---|
| Selection thresholds derived from parameters, guarded | A fixed 2.2 mm band met a 2.2 mm pocket: a third of the load vanished, a 640 MPa artefact at a support |
| Check support reactions per node, not summed | A 35 / 65 load split hid as a 9.4 kN couple behind a zero sum; 959 MPa at a support node |
| Workers never stop on a time budget and report success | A 14 h run left 30 % of the pairs unchecked while the report said "all pairs" |
| Check extreme settings and fine steps near events | Piston-to-valve 1.34 mm < 1.5 mm at full phaser advance, invisible at mid phaser |
| Set MeshSizeMin and prove the refinement | Three "refined" meshes were all the same 1.0 mm mesh |
| A method that fails production parts cannot judge yours | Hot fatigue "failed" a crown at production temperatures -> NOT ASSESSABLE |
| Never record a decision on the user's behalf | A recommendation was logged as the user's choice and had to be corrected |
| Reports never print stale or unconverged numbers | Records are checked for failure, completeness, convergence and input digest |

## Before you say something is done

- The record exists, is valid, complete, current (input digest) and, for peaks, converged or labelled.
- Checked count = candidate count; extremes included; guards passed with their numbers in the record.
- PROGRESS.md and DECISIONS.md updated; open items listed; the user's decisions quoted, none invented.
- Numbers you tell the user are read from the records, with the file they come from.

## Reference index

| File | Read when |
|---|---|
| `references/01-project-setup.md` | starting a project; decision log, progress, statuses |
| `references/02-data-provenance.md` | research, tags, sources, estimates |
| `references/03-parametric-cad.md` | params file, CAD structure, caching, kernel habits |
| `references/04-verification-interference.md` | interference and clearance checks |
| `references/05-fe-discipline.md` | any FE or thermal case, convergence, singularities |
| `references/06-sanity-rules.md` | judging a result, material data, calibrations |
| `references/07-heavy-jobs.md` | anything that runs longer than a few minutes or needs GBs of RAM |
| `references/08-git-publishing.md` | commits, large files, monorepos, publishing |
| `references/09-reporting.md` | writing records and the report |
| `references/10-working-with-user.md` | decisions, options, explanations, long runs, pushes |
| `references/11-video-renders.md` | presentation videos |

| Script (copy into the project) | Purpose |
|---|---|
| `scripts/new_project.py` | create the project skeleton and copy the tools |
| `scripts/regen_runner.py` | staged regeneration: per-stage logs, summary.json, peak RAM, stop on first failure, `--from` |
| `scripts/interference_check.py` | static + kinematic checks, expected contacts, watches, completeness (`--self-test`) |
| `scripts/fe_guards.py` | load / heat / area / volume / support / threshold / mesh guards, case runner (`--self-test`) |
| `scripts/convergence_study.py` | convergence verdict, extrapolations, official value as a recorded decision |
| `scripts/evidence.py` | record provenance and the report's "not evaluated - OPEN" logic, status words |
| `scripts/params_audit.py` | tags, sources, reasons, repeated literals |
| `scripts/publish_split.py` | split, strip, rewrite, verify, then (only when asked) push |
| `scripts/render_video.py` | optional PyVista preview / 1080p video |
