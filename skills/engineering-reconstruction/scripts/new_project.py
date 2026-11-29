"""Create a reconstruction project from the skill's template: the numbered folder skeleton, control documents
(EXECUTION_STRATEGY, DECISIONS, PROGRESS, RESEARCH_LOG, REQUIREMENTS_AND_ACCEPTANCE), a parameter file, a runnable example
chain (CAD -> interference model -> FE case with guards -> evidence-checked report), stages.json, publish.json and the
generic tools copied into tools/ (and the two library helpers into src/<package>/).

    python <skill>/scripts/new_project.py C:/work/single_cyl --name "Single-cylinder engine" --system "a 125 cc single-cylinder engine" --package single_cyl
    python <skill>/scripts/new_project.py ./pump --name "Gear pump" --package gearpump --dry-run

Existing files are never overwritten: if any target file exists the script lists them and stops (exit 1) unless
--skip-existing is given, which keeps the existing files and adds only the missing ones.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "templates", "project")
FOLDERS = {
    "00_PROJECT_CONTROL": "execution strategy, decision log, progress / resume notes",
    "01_RESEARCH": "research log with sources and confidence levels; sources/ (git-ignored) for local copies of third-party documents",
    "02_ENGINEERING_REQUIREMENTS": "requirements trace and generated acceptance table",
    "03_REFERENCE_SPECIFICATIONS": "reference specification and the generated master parameter table",
    "04_MASTER_CAD": "how the parametric master model is defined and edited (datums, frames, skeleton)",
    "05_COMPONENT_CAD": "every part as STEP + BREP (generated)",
    "06_ASSEMBLIES": "assembly summary, views, interference report (generated)",
    "07_ENGINEERING_DRAWINGS": "drawing sheets (generated)",
    "08_SIMULATIONS": "analytical/ and fea/ result records (generated, JSON with provenance)",
    "09_ANIMATIONS": "animations and videos (preview/ is git-ignored)",
    "10_BOM_AND_PROCUREMENT": "bill of materials (generated)",
    "11_MANUFACTURING_DOCUMENTATION": "materials, processes, tolerance classes",
    "12_FINAL_REPORT": "engineering report (generated from the evidence records)",
    "13_EXPORTS_STEP": "large STEP exports - git-ignored, regenerate",
    "14_EXPORTS_STL_3MF": "mesh exports - git-ignored, regenerate",
    "tools": "regeneration runner, checks, publish script (copied from the skill; adapt freely)",
}
TOOLS = ["regen_runner.py", "interference_check.py", "convergence_study.py", "params_audit.py", "publish_split.py", "render_video.py"]
LIBS = ["fe_guards.py", "evidence.py"]
TEXT = (".md", ".py", ".json", ".in", ".txt", "_gitignore", "_gitattributes")
DOTFILES = {"_gitignore": ".gitignore", "_gitattributes": ".gitattributes"}   # stored without the dot so they do not act inside the skill


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("target")
    ap.add_argument("--name", required=True, help="project name, e.g. 'Single-cylinder engine reconstruction'")
    ap.add_argument("--system", help="what is reconstructed, e.g. 'a 125 cc air-cooled single-cylinder engine'")
    ap.add_argument("--package", required=True, help="Python package name (lowercase, letters / digits / _)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--git", action="store_true", help="git init the target unless it is already inside a repository "
                    "(in a monorepo: create a branch and use scoped commits instead - references/08-git-publishing.md)")
    a = ap.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]*", a.package):
        sys.exit("--package must be a valid lowercase Python identifier")
    subs = {"{{PROJECT_NAME}}": a.name, "{{SYSTEM}}": a.system or a.name, "{{PACKAGE}}": a.package,
            "{{DATE}}": _dt.date.today().isoformat()}
    target = os.path.abspath(a.target)

    plan = []                                                    # (source or None, destination, text?)
    for d, dirs, files in os.walk(TEMPLATE):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            src = os.path.join(d, f)
            rel = os.path.relpath(src, TEMPLATE).replace("__PACKAGE__", a.package)
            rel = os.path.join(os.path.dirname(rel), DOTFILES[f]) if f in DOTFILES else rel
            plan.append((src, os.path.join(target, rel), f.endswith(TEXT)))
    for f in TOOLS:
        plan.append((os.path.join(HERE, f), os.path.join(target, "tools", f), False))
    for f in LIBS:
        plan.append((os.path.join(HERE, f), os.path.join(target, "src", a.package, f), False))
    for folder, purpose in FOLDERS.items():
        readme = os.path.join(target, folder, "README.md")
        if not any(dst.startswith(os.path.join(target, folder) + os.sep) for _, dst, _ in plan):
            plan.append((None, readme, f"# {folder}\n\n{purpose}\n"))

    existing = [dst for _, dst, _ in plan if os.path.exists(dst)]
    if existing and not a.skip_existing:
        print("these files exist - nothing written (use --skip-existing to add only the missing files):")
        for e in existing:
            print("  ", os.path.relpath(e, target))
        sys.exit(1)
    for src, dst, text in plan:
        if os.path.exists(dst):
            print("keep   ", os.path.relpath(dst, target))
            continue
        print("create ", os.path.relpath(dst, target))
        if a.dry_run:
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if src is None:
            with open(dst, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        elif text:
            with open(src, encoding="utf-8") as fh:
                body = fh.read()
            for k, v in subs.items():
                body = body.replace(k, v)
            with open(dst, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
        else:
            shutil.copyfile(src, dst)
    left = [k for k in subs if any(k in open(d, encoding="utf-8").read() for _, d, t in plan if t and os.path.exists(d) and not a.dry_run)]
    if left:
        print("warning: placeholders left:", left)
    if a.git and not a.dry_run:
        import subprocess
        inside = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=target, capture_output=True, text=True)
        if inside.returncode == 0:
            print(f"git: {target} is inside the repository {inside.stdout.strip()} - not initialised; use a branch + scoped commits")
        else:
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=target, check=True)
            print("git: initialised (branch main) - commit the skeleton before the first change")
    print(f"""
{'planned' if a.dry_run else 'created'} {target}
next steps (from the project folder):
  1. environment: python -m venv .venv  (or uv venv --python 3.12), then
       .venv/Scripts/python -m pip install -r requirements.in      (.venv/bin/python on Linux / macOS)
       .venv/Scripts/python -m pip freeze > requirements.txt        (pin the versions; commit both)
     or reuse an existing environment that already has build123d, gmsh, scikit-fem, numpy, scipy, psutil
  2. .venv/Scripts/python tools/regen_runner.py stages.json        (example chain, about a minute)
  3. read 12_FINAL_REPORT/REPORT.md, then replace the example (params.py, cad.py, model.py, fe_case.py)""")


if __name__ == "__main__":
    main()
