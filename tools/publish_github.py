"""Publish this skill from the monorepo to github.com/<gh user>/engineering-reconstruction-skill with the skill's own
generic publish script (split, strip, rewrite, verify; push only with --push).  Configuration: ../publish.json.

    python tools/publish_github.py                          # dry run: build + verify, prints the folder
    python tools/publish_github.py --push --create public   # first publish
    python tools/publish_github.py --push                   # later: fast-forward
    (any publish_split.py option works here too, e.g. --author-name <handle>)
"""
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.argv = [os.path.join(ROOT, "skills", "engineering-reconstruction", "scripts", "publish_split.py"),
            os.path.join(ROOT, "publish.json")] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
