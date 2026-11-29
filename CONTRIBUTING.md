# Contributing

Contributions are welcome - from a typo fix to a new verification tool. The most valuable ones are **lessons from your
own reconstruction projects**: a check that would have caught a mistake you made, written up as a rule plus a short case
study (what went wrong, how it showed, what fixed it).

## What fits

- **Case studies and rules** for `skills/engineering-reconstruction/references/` - generalised, with the failure and the
  fix. Numbers are fine when they come from your own public work.
- **Bug fixes** in the scripts, with a test that shows the bug before and passes after.
- **New guards and checks** (FE, interference, provenance, publishing) - each with a self-test that shows it REJECTING a
  planted fault, not only accepting a good case.
- **Other toolchains**: CalculiX, FreeCAD, OpenFOAM, CadQuery - as optional paths that keep the same rules.
- **Platform fixes** (Linux / macOS are less tested than Windows) and clearer wording anywhere.

## Ground rules

- **No proprietary or confidential data**, no third-party documents (cite them instead), no manufacturer logos or
  drawings. Use product names only to identify a system.
- **Keep the scripts generic**: no project-specific code or data, standard library first, heavy libraries imported
  lazily, forward slashes in paths, Windows / Linux / macOS.
- **Fail loudly**: a tool that can return a partial or wrong result must stop with a non-zero exit code instead.
- **Keep the skill lean**: `SKILL.md` under 500 lines, the description under 1,024 characters, references one level
  deep (a table of contents in any reference over 100 lines).
- Be kind in reviews and issues - see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## How

1. Fork the repository and create a branch.
2. Make the change. If you change a script, update the reference that documents it (real flags and function names).
3. Run the checks (Python 3.12 recommended; `pip install numpy scipy psutil build123d gmsh scikit-fem`):
   ```
   claude plugin validate .                                          # if you have Claude Code
   python skills/engineering-reconstruction/scripts/fe_guards.py --self-test
   python skills/engineering-reconstruction/scripts/interference_check.py --self-test
   python skills/engineering-reconstruction/scripts/new_project.py scratch/p --name "Check" --package chk
   cd scratch/p && python tools/regen_runner.py stages.json          # the example chain: every stage must exit 0
   ```
   (`scratch/` is git-ignored.)
   The same checks run automatically on every pull request (GitHub Actions, `.github/workflows/checks.yml`).
4. Open a pull request and fill in the template: what changed, why, and what you tested - including what you did NOT
   test.

## Licence

By contributing you agree that your contribution is licensed under the [MIT licence](LICENSE) of this repository.
