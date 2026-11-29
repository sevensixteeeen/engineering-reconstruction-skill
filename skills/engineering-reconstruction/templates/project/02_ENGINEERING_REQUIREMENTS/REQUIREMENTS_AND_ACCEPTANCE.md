# Engineering requirements and acceptance - {{PROJECT_NAME}}

Requirements come from the brief (section numbers in brackets). "Where" points to the deliverable that answers it.
The acceptance table is GENERATED from the evidence records by the report stage - do not edit statuses by hand.

Status words (use only these):

| Status | Meaning |
|---|---|
| COMPLETE | evaluated by a complete, current, valid result and the criterion is met |
| PARTIAL | evaluated; part of it is not met or not covered (say which part) |
| UNVERIFIED | a result exists but the evidence is incomplete (targeted / sampled check, incomplete run, unconverged) |
| NOT ASSESSABLE | the method cannot separate good from bad with the data available (say what data would decide it) |
| OPEN | not evaluated yet, or the record is missing / failed / stale |

## Requirements trace

| ID | Requirement (brief section) | Where | Status |
|---|---|---|---|
| R-01 | Reference specification with sources and confidence levels [ ] | `01_RESEARCH/`, `03_REFERENCE_SPECIFICATIONS/` | OPEN |
| R-02 | Parametric CAD of every part, single parameter file [ ] | `src/{{PACKAGE}}/`, `05_COMPONENT_CAD/` | OPEN |
| R-03 | Assembly free of unintended interference, static and over the motion [ ] | `06_ASSEMBLIES/interference_report.json` | OPEN |
| R-04 | Structural / thermal checks of the critical parts with stated BCs and limits [ ] | `08_SIMULATIONS/` | OPEN |
| R-05 | Never invent proprietary data; label every assumption [ ] | tags in `params.py`, `DECISIONS.md` | OPEN |

## Acceptance criteria (generated)

| Criterion | Status | Evidence |
|---|---|---|
| (written by the report stage) | | |
