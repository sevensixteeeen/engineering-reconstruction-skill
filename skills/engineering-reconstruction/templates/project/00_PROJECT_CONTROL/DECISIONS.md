# Engineering decision log - {{PROJECT_NAME}}

Rules:
- Every decision gets the next number (D-001, D-002, ...). Entries are never edited to change what was decided: a change is
  a NEW entry that says **"Supersedes D-xxx"** (or "Revises", "Closes"), and the old entry gets only a one-line pointer
  ("**Superseded by D-yyy.**") at the start of its text.
- A decision of the user is recorded with the date and, where it matters, their words in quotes
  ("decision of the user 2026-01-15: 'R2.5 stays'"). Never record a decision on the user's behalf: if the user has not
  decided, the entry says **open - user decides** and lists the options with numbers.
- Every changed value is changed in `src/{{PACKAGE}}/params.py` in the same commit, with its tag.
- Boundary conditions, convergence rules, official-value rules and acceptance criteria are decisions too.
- Tags: `PUB` published by the manufacturer, `SEC` secondary source only, `CALC` calculated here, `EST` engineering
  estimate. Cite sources as [S<n>] from `01_RESEARCH/RESEARCH_LOG.md`.

| ID | Date | Decision | Basis (problem, options, evidence) | Tag |
|---|---|---|---|---|
| D-001 | {{DATE}} | CAD is programmatic (build123d / OpenCascade). The native model is the Python source + `params.py` + BREP; neutral exports STEP / STL. | No desktop CAD needed; code-CAD is parametric, diffable and regenerable. | - |
| D-002 | {{DATE}} | Global frame: X = <main axis>, Z up, origin at <datum>. Units mm, N, MPa, K. | One datum for every part. | EST |

<!-- Example of a superseding entry:
| D-014 | 2026-02-03 | **Supersedes D-009.** Fillet radius 2.5 mm (was 1.6 mm); shell width 12.2 mm. Decision of the user 2026-02-03: option (b). | Combined fatigue factor 1.42 with R1.6 misses the 1.5 criterion (D-013); option (b) 1.73. Options compared in the table below. | CALC |
-->

## Open items requiring a decision or later confirmation

Each item: what is open, why it matters, the options with numbers, what would close it.

- **Acceptance criteria - user decides.** The criteria in `params.py` are provisional (EST) until the user chooses them.
- **Licence of the published repository - user decides** before the first publish (e.g. MIT, CC-BY-4.0 for documents,
  or none = all rights reserved). Add LICENSE at the project root.
- **Runs the user could not be asked about** (unattended / headless work): choices made there are recorded as
  "provisional - EST, pending the user's decision", never as the user's decision.
