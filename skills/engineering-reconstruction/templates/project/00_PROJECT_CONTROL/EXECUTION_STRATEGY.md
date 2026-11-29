# Execution strategy - {{PROJECT_NAME}}

Read this first when resuming. Then `PROGRESS.md` (where we are) and `DECISIONS.md` (what is fixed and why).

## 1. What this project is

An engineering-grade digital reconstruction of {{SYSTEM}} from **public information**. It is not manufacturer data and
contains no proprietary drawings. Every value is tagged:

| Tag | Meaning |
|---|---|
| `PUB` | published by the manufacturer (press material, technical literature, papers by the manufacturer's engineers) |
| `SEC` | secondary sources only (spec databases, press articles) - unconfirmed |
| `CALC` | calculated in this project from other values |
| `EST` | engineering estimate chosen in this project, with the reason |

## 2. Environment found on this machine ({{DATE}})

| Capability | Status | Consequence |
|---|---|---|
| CAD | build123d (OpenCascade) in `.venv` | native model = Python + BREP; STEP / STL exports |
| FE | gmsh + scikit-fem | linear static / steady thermal; no contact, plasticity or fatigue solver |
| CFD | none | 0-D / 1-D models only - never called CFD |
| RAM | __ GB total, __ GB usually free | largest FE case sized to fit; one heavy job at a time |
| GPU | __ | renders: preview first, 1080p only after approval |

## 3. Method

1. **Single source of truth:** `src/{{PACKAGE}}/params.py` holds every master dimension with its tag. No dimension is typed twice.
2. **Top-down:** research -> reference spec -> layout -> analytical sizing -> component CAD -> assembly + interference
   -> FE -> documentation.
3. **Regenerable:** every output is written by a script; outputs are never edited by hand.
4. **Evidence over prose:** a number is reported only from a valid, current result record; otherwise "not evaluated - OPEN".
5. **Decisions are logged** (`DECISIONS.md`), the user decides material questions.
6. **Resume from files:** after every step `PROGRESS.md` says what was done, verified and next.

## 4. Stages

| # | Stage | Main outputs |
|---|---|---|
| 0 | Environment, skeleton | this folder |
| 1 | Research | `01_RESEARCH/` |
| 2 | Requirements + reference spec | `02_.../`, `03_.../` |
| 3 | Architecture + analytical models | `src/{{PACKAGE}}/`, `08_SIMULATIONS/analytical/` |
| 4 | Component CAD | `05_COMPONENT_CAD/` |
| 5 | Assembly, interference, exports | `06_.../`, `13_.../`, `14_.../` |
| 6 | Drawings, views, animations | `07_.../`, `09_.../` |
| 7 | FE / thermal | `08_SIMULATIONS/fea/` |
| 8 | BOM, manufacturing notes | `10_.../`, `11_.../` |
| 9 | Report, acceptance | `12_FINAL_REPORT/` |

## 5. Honest scope limits (decided up front)

- No proprietary geometry is available; internal dimensions are `EST` / `CALC`.
- Linear FE only; no CFD; no fatigue solver (fatigue is assessed by hand against stated material data).
- The package is a concept-level foundation, not a release-to-manufacture data set.
