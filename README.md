# Engineering reconstruction - a Claude Code skill

A skill that teaches Claude Code how to build an **honest, engineering-grade digital reconstruction of a real mechanical
system** - an engine, a gearbox, a pump, a compressor, a mechanism - from public information, on an ordinary PC:
parametric code-CAD, interference checks over the motion, analytical models, finite-element checks with mesh
convergence, long regeneration runs on limited RAM, a report that never prints a number it cannot back, and a safe
publish to GitHub.

It captures a **method**, not a product: the project structure, the provenance rules, the checks and the tools that a
full engine reconstruction ended up needing - each rule paired with the real failure that made it necessary (a 2.2 mm
threshold that unloaded a third of a piston crown, an interference run that silently skipped 30 % of its pairs, a support
load split 35 / 65 that hid behind a zero sum, and more).

## What you get

| Part | Content |
|---|---|
| `skills/engineering-reconstruction/SKILL.md` | the workflow (setup -> research -> requirements -> params -> CAD -> interference -> FE -> sanity review -> long runs -> report -> publish) and the rules |
| `references/` | one file per topic with case studies: project setup, data provenance, parametric CAD, interference verification, FE discipline, sanity rules, heavy jobs on a consumer PC, git and publishing, reporting, working with the user, video renders |
| `templates/project/` | numbered folder skeleton, decision log, progress file, requirements and acceptance, research log, `params.py` with provenance tags, a runnable example chain |
| `scripts/` | generic tools: project generator, regeneration runner, interference checker, FE guards, convergence study, evidence / report helper, parameter audit, publish script, video renderer |

The scripts are plain Python. The runner, convergence study, evidence helper, parameter audit and publish script need only
the standard library (plus `psutil` for RAM figures and `git-filter-repo` for publishing); the CAD / FE parts use
build123d, gmsh, scikit-fem and numpy; videos use PyVista and imageio-ffmpeg.

## Install

**As a Claude Code plugin (recommended):** in a Claude Code session

```
/plugin marketplace add sevensixteeeen/engineering-reconstruction-skill
/plugin install engineering-reconstruction@engineering-reconstruction-skill
```

or from a shell: `claude plugin marketplace add sevensixteeeen/engineering-reconstruction-skill` and
`claude plugin install engineering-reconstruction@engineering-reconstruction-skill`. The skill is then available as
`/engineering-reconstruction:engineering-reconstruction`, and Claude also loads it by itself when a task fits.

**Manually:** copy the folder `skills/engineering-reconstruction` to `~/.claude/skills/engineering-reconstruction`
(personal) or to `.claude/skills/engineering-reconstruction` in a project, then run `/reload-skills` or start a new
session. Invoke it as `/engineering-reconstruction`.

## Quick start

Ask Claude Code something like:

> Set up a reconstruction project for a 125 cc air-cooled single-cylinder engine in `C:\work\single_cyl`, from public
> data. Start with the folder structure and the parameter file, then a first CAD of the crank train.

The skill creates the project with `scripts/new_project.py`, which copies the tools into the project's `tools/` folder.
Then it checks that the example chain runs (`python tools/regen_runner.py stages.json`: parameter audit -> CAD ->
interference check -> FE case with guards -> report) before it replaces the example with your system. Long runs are
handed to you as commands for your own terminal, and nothing is pushed to GitHub without your OK.

Requirements: Python 3.10+ (3.12 recommended for the CAD kernel wheels), git; for CAD / FE `pip install build123d gmsh
scikit-fem numpy scipy psutil`; for publishing `pip install git-filter-repo` and the GitHub CLI (`gh auth login`).

## Worked example

The method comes from **[w16-engine-reconstruction](https://github.com/sevensixteeeen/w16-engine-reconstruction)**
(tag `v1.0-concept`): a concept-level reconstruction of a quad-turbocharged W16 engine with 151 parametric part numbers,
an all-pairs and kinematic interference check, analytical cycle / dynamics / thermal models, FE of the critical parts with
mesh convergence, a decision log of 50 numbered decisions and an evidence-generated report. Its `DECISIONS.md` and
`PROGRESS.md` show the method in use, including the mistakes the references describe.

## Independence and trademarks

The worked example is an **independent reconstruction from public data**. It contains no manufacturer drawings, CAD or
documents and is not manufacturer data; it is not affiliated with or endorsed by any manufacturer, and product names are
used only to identify the system studied. This skill contains no data of that product at all - only the generic method,
templates and tools. Projects made with it are told to do the same: tag every value, cite sources instead of copying
them, never invent proprietary data, and carry an independence note.

Nothing produced with this skill is released for manufacture; the FE and analytical checks are concept-level engineering
with stated limits.

## Contributing

Contributions are welcome: lessons and case studies from your own reconstruction projects, bug fixes, new guards and
checks, other toolchains, platform fixes and clearer wording. Fork, branch, run the checks and open a pull request -
see [CONTRIBUTING.md](CONTRIBUTING.md). Every pull request runs the self-tests and the example project chain
automatically. Please follow the [code of conduct](CODE_OF_CONDUCT.md), and never include proprietary data or
third-party documents.

## Licence

MIT - see `LICENSE`. Contributions are accepted under the same licence.
