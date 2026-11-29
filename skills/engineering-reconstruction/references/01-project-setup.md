# 01 Project setup: folders, decision log, progress, requirements

Contents: folder skeleton · DECISIONS.md · PROGRESS.md · requirements and acceptance statuses · environment survey · case studies

## Folder skeleton

Create it with `scripts/new_project.py --git` (never by hand, so every project looks the same; `--git` initialises a
standalone repository and does nothing inside an existing one), then the environment (SKILL.md stage 0):

```
00_PROJECT_CONTROL/   EXECUTION_STRATEGY.md, DECISIONS.md, PROGRESS.md
01_RESEARCH/          RESEARCH_LOG.md (sources/ is git-ignored)
02_ENGINEERING_REQUIREMENTS/  REQUIREMENTS_AND_ACCEPTANCE.md
03_REFERENCE_SPECIFICATIONS/  reference spec, generated parameter table
04_MASTER_CAD/        datums, frames, how the parametric model is edited
05_COMPONENT_CAD/     STEP + BREP per part (generated)
06_ASSEMBLIES/        assembly summary, views, interference report (generated)
07_ENGINEERING_DRAWINGS/  08_SIMULATIONS/  09_ANIMATIONS/  10_BOM_AND_PROCUREMENT/
11_MANUFACTURING_DOCUMENTATION/  12_FINAL_REPORT/
13_EXPORTS_STEP/  14_EXPORTS_STL_3MF/   large exports - git-ignored, regenerated
src/<package>/        params.py (single source of truth), inputs.py (what each result depends on), CAD, FE, report
tools/                regen_runner, interference_check, convergence_study, params_audit, publish_split, render_video
stages.json           the regeneration chain;  publish.json  what the publish script strips
```

Why numbered folders: a reader (or a new session) finds the evidence for any claim in seconds, and the publish script
can strip the export folders by name.

## DECISIONS.md

One table, numbered D-001, D-002, ... Columns: ID, date, decision, basis (problem, options, evidence), tag.

- **Superseded, never edited.** To change a decision write a new entry "**Supersedes D-018.** ..." and put only a pointer
  ("**Superseded by D-031.**") at the start of the old one. The log then shows why every value is what it is, including
  the values that turned out wrong - which is where the lessons are.
- **The user's decisions are quoted and dated**: "decision of the user 2026-11-25: option (b)". Short quotes of the
  user's own words where the wording matters ("R2.5 stays (better margin either way)").
- **Never record a decision on the user's behalf.** If the user has not decided, the entry says *open - user decides*
  and lists the options with their numbers. Writing "decided" for a recommendation is a false record.
- **Boundary conditions, convergence rules, official-value rules and acceptance criteria are decisions** - they change
  results as much as geometry does (see 05-fe-discipline.md).
- Every decision that changes a value changes `params.py` in the same commit.
- An "Open items" list at the end: what is open, why it matters, the options, what would close it. Strike items through
  with a pointer when they are resolved ("~~...~~ - resolved by D-047").

## PROGRESS.md

The resume file. Newest entry first. Each entry says: what was done; what was **verified** and how (command, record file);
what is **not** verified; what failed; what is next; what waits for a decision of the user; which commits / tags hold the
state. A new session must be able to continue from PROGRESS.md + DECISIONS.md alone.

Write numbers with the record they come from (`08_SIMULATIONS/fea/crank.json`), so the next session can check them.

## Requirements and acceptance

`REQUIREMENTS_AND_ACCEPTANCE.md`: a trace table (requirement -> where it is answered) and an acceptance table that the
report stage GENERATES from the evidence records (never typed by hand). Use only these status words:

| Status | Use when |
|---|---|
| COMPLETE | evaluated by a complete, current, valid result and the criterion is met |
| PARTIAL | evaluated; part is not met or not covered - say which part |
| UNVERIFIED | a result exists but the evidence is incomplete (targeted / sampled check, incomplete run, unconverged peak) |
| NOT ASSESSABLE | the method cannot separate good from bad with the available data - say what data would decide it |
| OPEN | not evaluated, or the record is missing / failed / stale |

"done", "PASS" and "NOT VERIFIED" are not statuses. `scripts/evidence.py` computes them: `status_of(ev, meets=...)` for
a loaded record (missing / failed / stale -> OPEN, incomplete / unconverged / targeted -> UNVERIFIED, criterion missed ->
PARTIAL) and `status(evaluated, meets, assessable, verified)` from booleans. Criteria themselves are decisions of the user,
kept as tagged values in `params.py` and marked provisional until decided.

## Environment survey (stage 0)

Before planning, record in EXECUTION_STRATEGY.md what the machine has: Python version and whether the CAD kernel has
wheels for it, CAD / FE / CFD tools, total and usually-free RAM, GPU, disk, network speed. Then write the honest scope
limits that follow from it (e.g. "no CFD: 1-D models only, never called CFD"; "linear FE only"). Decide them up front, so
the report does not have to apologise later.

## Case studies (worked example: the W16 reconstruction)

- **A recommendation recorded as a decision.** A commit recorded option (c) "with a damper limit" as the user's decision;
  the user had not decided. It was corrected in the next commit, and the decision log now quotes the user's actual choice
  (option (b)). The rule "never record on the user's behalf" exists because of this.
- **The decision log as the memory of the project.** Over 50 decisions, many superseded (D-008 by D-018, D-035 by D-036
  and D-037). Because nothing was edited away, every later session could see, for example, that the first row offset was
  a free choice and the second one a documented family value - and why that mattered for traceability.
- **Literal brief vs public record.** The brief said "four cylinder heads"; the public record shows two castings serving
  four cylinder rows. The decision (D-003) records the reading of the brief and why following it literally would
  contradict the sources. Do this whenever the brief and the evidence disagree: decide openly, do not silently pick one.
