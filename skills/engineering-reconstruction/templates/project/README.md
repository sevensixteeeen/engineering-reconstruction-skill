# {{PROJECT_NAME}}

> **Independent reconstruction from public data.** Not manufacturer data; contains no manufacturer drawings, CAD or
> documents. Every value is reconstructed from published sources (listed with confidence levels in `01_RESEARCH`) or is an
> engineering estimate, and is tagged PUB / SEC / CALC / EST. Not affiliated with or endorsed by the manufacturer; names
> are used only to identify the system studied. Not released for manufacture.

Concept-level digital engineering of {{SYSTEM}}: parametric code-CAD, interference checks, analytical models and FE.

Start with `12_FINAL_REPORT/`. To continue the work, read `00_PROJECT_CONTROL/PROGRESS.md`.

| Folder | Content |
|---|---|
| `00_PROJECT_CONTROL` | execution strategy, decision log, progress / resume notes |
| `01_RESEARCH` | source log with confidence levels (third-party documents are cited, not included) |
| `02_ENGINEERING_REQUIREMENTS` | requirements trace and acceptance table |
| `03_REFERENCE_SPECIFICATIONS` | reference specification, master parameter table |
| `04_MASTER_CAD` | how the parametric master model is defined and edited |
| `05_COMPONENT_CAD` | every part as STEP + BREP |
| `06_ASSEMBLIES` | assembly, views, interference report |
| `07_ENGINEERING_DRAWINGS` | drawing sheets |
| `08_SIMULATIONS` | analytical and FE result records |
| `09_ANIMATIONS` | animations, videos |
| `10_BOM_AND_PROCUREMENT` | bill of materials |
| `11_MANUFACTURING_DOCUMENTATION` | materials, processes, tolerance classes |
| `12_FINAL_REPORT` | engineering report |
| `13_EXPORTS_STEP`, `14_EXPORTS_STL_3MF` | large exports - **not in git, regenerate** |
| `src/{{PACKAGE}}` | parametric model, calculations, generators |
| `tools` | regeneration runner, checks, publish script |

## Regenerating

```
python -m venv .venv                      # or: uv venv --python 3.12   (Python 3.12: CAD-kernel wheels exist for it)
.venv/Scripts/python -m pip install -r requirements.txt      # Windows; .venv/bin/python on Linux / macOS
.venv/Scripts/python tools/regen_runner.py stages.json --list
.venv/Scripts/python tools/regen_runner.py stages.json
```

`requirements.txt` holds the pinned versions; it is made once from `requirements.in`
(`pip install -r requirements.in` then `pip freeze > requirements.txt`, or `uv pip compile requirements.in -o requirements.txt`)
and committed, so a regeneration months later uses the same solver and kernel versions.

Logs and peak RAM per stage: `regen_logs/summary.json`. The chain stops at the first failing stage.
