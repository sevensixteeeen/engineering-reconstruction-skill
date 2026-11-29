"""Publish one project folder of a git repository (for example one project of a monorepo) as its own GitHub repository.

Takes the COMMITTED history of one branch (never the working tree) and, in a fresh clone in a new folder:
  1. keeps only the project folder, with its history (git filter-repo --subdirectory-filter; skipped for subdir ".");
  2. strips from the whole history: the configured paths (generated exports, environments, caches, logs, third-party
     documents) and every file larger than max_mb (default 50 MB);
  3. replaces local absolute paths (the project, the repository, the home folder) and configured strings in text files;
  4. rewrites every commit e-mail to the GitHub noreply address of the logged-in gh account (or --email);
  5. verifies the result - no blob > max_mb, none of the stripped paths, no sensitive file names (.env, keys,
     credentials), no token / key patterns, no home path, no other e-mail - and stops with exit 1, nothing pushed, if a
     check fails;
  6. only with --push: pushes it to github.com/<gh user>/<repo> (created with --create public|private if missing).

The rewrite is deterministic, so a re-publish after new commits is a fast-forward push; --force is needed only after the
published history itself was rewritten (e.g. a changed strip list).  The source repository is only read.

Configuration (publish.json in the project folder; the folder that holds it is the project unless "subdir" is given):
    {"repo": "my-project-reconstruction", "description": "...", "branch": "my-project",
     "strip_paths": ["13_EXPORTS_STEP/", "14_EXPORTS_STL_3MF/", "01_RESEARCH/sources/", ".venv/", ".cache/", "regen_logs/"],
     "strip_globs": ["*/__pycache__/*", "*.pyc"], "max_mb": 50, "replace": {"Old Display Name": "<author>"}}
"branch" defaults to the current branch (set it in a monorepo where the project has its own branch); "max_mb" is MiB;
"author_name" (or --author-name) rewrites the author / committer name of every commit - otherwise names are kept.
"replace" is for NON-secret strings only - the config is committed.  A secret that reached the history must be revoked
first; then remove it with --replace-file <file outside the repository> (lines 'literal==>new' or 'regex:...==>new').

Needs git, git-filter-repo (pip / uv install git-filter-repo) and, for the noreply address and --push, the GitHub CLI
logged in (gh auth login).

    python tools/publish_split.py publish.json                         # build + verify only (dry run), prints the folder
    python tools/publish_split.py publish.json --push --create public  # first publish (ask the owner first)
    python tools/publish_split.py publish.json --push                  # later: fast-forward
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# Token / key patterns.  Lines carrying the marker "publish-scan: allow" are not reported - that is how this definition
# (and documentation that must show a pattern) passes the scan.  Use the marker sparingly and never on real values.
SECRET_RE = (r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20}|sk-[A-Za-z0-9_-]{20,}"  # publish-scan: allow
             r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}"  # publish-scan: allow
             r"|hf_[A-Za-z0-9]{30,}|(api[_-]?key|secret|passw(or)?d|token)\s*[:=]\s*[\"'][^\"']{8,}")  # publish-scan: allow
ALLOW_MARK = "publish-scan: allow"
SENSITIVE_NAMES = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|id_rsa.*|id_ed25519.*|credentials.*\.json|settings\.local\.json|\.npmrc|\.pypirc|\.netrc)$", re.I)
DEFAULT_STRIP = [".venv/", ".cache/", "regen_logs/"]
DEFAULT_GLOBS = ["*/__pycache__/*", "*.pyc", "*/.venv/*", "*/.cache/*"]


def path_variants(path):
    """Every spelling of a local path that can end up in a text file: native, forward slashes, JSON-escaped, and for a
    Windows drive path also Git-Bash / MSYS (/c/Users/...), WSL (/mnt/c/Users/...) and both cases of the drive letter."""
    out = [path, path.replace("\\", "/"), path.replace("\\", "\\\\")]
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", path)
    if m:
        drive, rest = m.group(1), m.group(2).replace("\\", "/")
        for d in (drive.lower(), drive.upper()):
            out += [f"{d}:\\" + rest.replace("/", "\\"), f"{d}:/{rest}", f"{d}:\\\\" + rest.replace("/", "\\\\")]
        out += [f"/{drive.lower()}/{rest}", f"/mnt/{drive.lower()}/{rest}", f"/{drive.upper()}/{rest}"]
    return list(dict.fromkeys(out))


def run(cmd, cwd=None, check=True, capture=True, stdin=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=capture, text=True, encoding="utf-8", errors="replace", input=stdin)
    if check and r.returncode != 0:
        sys.exit(f"FAILED: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r


def filter_repo_cmd():
    if run(["git", "filter-repo", "--version"], check=False).returncode == 0:
        return ["git", "filter-repo"]
    if run([sys.executable, "-m", "git_filter_repo", "--version"], check=False).returncode == 0:
        return [sys.executable, "-m", "git_filter_repo"]
    sys.exit("git-filter-repo not found: pip install git-filter-repo (into the interpreter that runs this script)")


def gh(*args, check=True):
    if not shutil.which("gh"):
        sys.exit("GitHub CLI (gh) not found - install it, or pass --email for a dry run")
    return run(["gh", *args], check=check)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("config", help="publish.json")
    ap.add_argument("--branch", help="branch to publish (default: config)")
    ap.add_argument("--repo", help="GitHub repository name (default: config)")
    ap.add_argument("--email", help="author e-mail for the published commits (default: noreply address of the gh account)")
    ap.add_argument("--out", help="folder for the published clone (default: a new temporary folder)")
    ap.add_argument("--push", action="store_true", help="push after a successful verification")
    ap.add_argument("--force", action="store_true", help="force-push (only after a rewrite of the published history)")
    ap.add_argument("--discard-remote-commits", action="store_true", help="with --force: allow deleting commits that exist "
                    "only on the published repository (contributors' merged work) - only with the owner's agreement")
    ap.add_argument("--create", choices=["public", "private"], help="create the GitHub repository if it does not exist")
    ap.add_argument("--author-name", help="author / committer name for every published commit (default: config "
                    "'author_name', else the names are kept as committed)")
    ap.add_argument("--replace-file", help="extra git-filter-repo replacement lines ('literal==>new' or 'regex:...==>new'), "
                    "kept OUTSIDE the repository - for strings that must not be written into publish.json")
    a = ap.parse_args()

    cfg_path = os.path.abspath(a.config)
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    cfg_dir = os.path.dirname(cfg_path)
    top = run(["git", "rev-parse", "--show-toplevel"], cwd=cfg_dir).stdout.strip()
    project = os.path.normpath(os.path.join(top, cfg["subdir"])) if cfg.get("subdir") else cfg_dir
    sub = os.path.relpath(project, top).replace("\\", "/")
    branch = a.branch or cfg.get("branch") or run(["git", "branch", "--show-current"], cwd=top).stdout.strip()
    repo = a.repo or cfg.get("repo") or sys.exit("no repository name: set 'repo' in the config or pass --repo")
    strip_paths = list(dict.fromkeys(DEFAULT_STRIP + cfg.get("strip_paths", [])))
    strip_globs = list(dict.fromkeys(DEFAULT_GLOBS + cfg.get("strip_globs", [])))
    max_mb = float(cfg.get("max_mb", 50))                    # MiB
    max_bytes = int(max_mb * 1024 * 1024)
    if max_bytes < 1:
        sys.exit("max_mb must be > 0")

    dirty = run(["git", "status", "--porcelain", "--", "."], cwd=project).stdout.strip()
    if dirty:
        print(f"note: uncommitted changes in {sub}/ are NOT published (only commits on {branch}):\n{dirty[:2000]}\n")
    head = run(["git", "rev-parse", "--short", branch], cwd=top).stdout.strip()
    fr = filter_repo_cmd()
    out = os.path.abspath(a.out or os.path.join(tempfile.gettempdir(), f"publish_{repo}_{time.strftime('%Y%m%d_%H%M%S')}"))
    if os.path.exists(out):
        sys.exit(f"{out} exists - choose another --out")
    work = tempfile.mkdtemp(prefix="publish_cfg_")

    print(f"[1] clone {branch} ({head}) of {top} -> {out}")
    run(["git", "clone", "-q", "--no-local", "--single-branch", "--branch", branch, top, out])
    if sub != ".":
        print(f"[2] keep only {sub}/ with its history")
        run(fr + ["--force", "--subdirectory-filter", sub], cwd=out)
    else:
        print("[2] whole repository (subdir '.')")

    print(f"[3] strip {strip_paths + strip_globs} and files > {max_mb:g} MiB ({max_bytes} bytes); replace local paths")
    objs = run(["git", "rev-list", "--objects", "--all"], cwd=out).stdout
    r = run(["git", "cat-file", "--batch-check=%(objecttype) %(objectsize) %(rest)"], cwd=out, stdin=objs)
    for size, name in sorted({(int(b[1]), b[2]) for b in (l.split(" ", 2) for l in r.stdout.splitlines()) if b[0] == "blob" and len(b) > 2 and int(b[1]) > max_bytes}, reverse=True):
        print(f"    stripping (> {max_mb:g} MiB): {name} ({size / 2**20:.2f} MiB) - keep it out of git, regenerate it or host it elsewhere")
    home = os.path.expanduser("~")
    pairs = [(project, "<project root>"), (top, "<repository root>"), (home, "~")]
    paths = {v: to for path, to in pairs for v in path_variants(path)}
    # longest first ('/mnt/c/Users/x' before '/c/Users/x', which it contains); case-insensitive, because Windows paths are
    repl = [f"regex:(?i){re.escape(v)}==>{to}" for v, to in sorted(paths.items(), key=lambda kv: -len(kv[0]))]
    repl += [f"{k}==>{v}" for k, v in (cfg.get("replace") or {}).items()]
    if a.replace_file:
        repl += [ln.rstrip("\r\n") for ln in open(a.replace_file, encoding="utf-8") if ln.strip()]
    repl_file = os.path.join(work, "replace.txt")
    with open(repl_file, "w", encoding="utf-8") as fh:
        fh.write("\n".join(repl) + "\n")
    cmd = fr + ["--force", "--invert-paths"]
    for p_ in strip_paths:
        cmd += ["--path", p_]
    for g in strip_globs:
        cmd += ["--path-glob", g]
    cmd += ["--strip-blobs-bigger-than", str(max_bytes), "--replace-text", repl_file]
    run(cmd, cwd=out)

    author = a.author_name or cfg.get("author_name")
    print("[4] commit e-mail" + (f" and author name ({author})" if author else " (author names kept - set author_name to change them)"))
    email, login = a.email, None
    if not email or a.push:
        u = json.loads(gh("api", "user").stdout)
        login = u["login"]
        email = email or f"{u['id']}+{login}@users.noreply.github.com"
    names = set(run(["git", "log", "--format=%an <%ae>%n%cn <%ce>"], cwd=out).stdout.split("\n")) - {""}
    mm = os.path.join(work, "mailmap.txt")
    with open(mm, "w", encoding="utf-8") as fh:
        for n in sorted(names):
            m = re.match(r"(.*) <(.*)>", n)
            fh.write(f"{author or m.group(1)} <{email}> {m.group(1)} <{m.group(2)}>\n")
    run(fr + ["--force", "--mailmap", mm], cwd=out)
    shutil.rmtree(work, ignore_errors=True)
    run(["git", "branch", "-M", "main"], cwd=out)
    run(["git", "config", "user.email", email], cwd=out)

    print("[5] verify")
    problems = []
    objs = run(["git", "rev-list", "--objects", "--all"], cwd=out).stdout
    r = run(["git", "cat-file", "--batch-check=%(objecttype) %(objectsize) %(rest)"], cwd=out, stdin=objs)
    blobs = [(int(b[1]), b[2] if len(b) > 2 else "") for b in (l.split(" ", 2) for l in r.stdout.splitlines() if l.startswith("blob "))]
    big = [b for b in blobs if b[0] > max_bytes]
    if big:
        problems.append(f"blobs > {max_mb:g} MiB: {big[:5]}")
    paths = set(run(["git", "log", "--all", "--name-only", "--format="], cwd=out).stdout.split("\n")) - {""}
    bad = sorted(p_ for p_ in paths if any(p_ == s.rstrip("/") or p_.startswith(s if s.endswith("/") else s + "/") or p_ == s for s in strip_paths)
                 or re.search(r"(^|/)(\.venv|\.cache|__pycache__)/", p_) or SENSITIVE_NAMES.search(p_))
    if bad:
        problems.append(f"stripped or sensitive paths still in history: {bad[:10]}")
    revs = run(["git", "rev-list", "--all"], cwd=out).stdout.split()
    hits = set()
    for ln in run(["git", "grep", "-I", "-n", "-E", SECRET_RE, *revs, "--", "."], cwd=out, check=False).stdout.splitlines():
        parts = ln.split(":", 3)
        if len(parts) == 4 and ALLOW_MARK not in parts[3]:
            hits.add(parts[1])
    if hits:
        problems.append(f"token / key patterns in: {sorted(hits)[:10]} (inspect; mark a documented pattern line with '{ALLOW_MARK}')")
    for needle in path_variants(home):
        h = run(["git", "grep", "-I", "-l", "-i", "-F", needle, *revs, "--", "."], cwd=out, check=False).stdout.split()
        if h:
            problems.append(f"local path {needle!r} in: {sorted(set(x.split(':', 1)[1] for x in h))[:10]}")
    emails = set(run(["git", "log", "--all", "--format=%ae%n%ce"], cwd=out).stdout.split()) - {email}
    if emails:
        problems.append(f"other commit e-mails left: {emails}")
    tree = run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=out).stdout.split("\n")
    for need in ("README.md", "LICENSE"):
        if need not in tree:
            print(f"    warning: no {need} at the top of the published tree")
    pack = re.search(r"size-pack: (.*)", run(["git", "count-objects", "-vH"], cwd=out).stdout).group(1)
    largest = sorted(blobs, reverse=True)[:3]
    print(f"    commits {len(revs)}, files in history {len(paths)}, files at HEAD {len([t for t in tree if t])}, pack {pack}")
    print("    largest blobs: " + ", ".join(f"{s / 2**20:.2f} MiB {n}" for s, n in largest))
    if problems:
        print("VERIFICATION FAILED - nothing pushed:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("    verification passed")

    if not a.push:
        print(f"\nbuilt and verified in {out} (dry run - not pushed; add --push)")
        return
    full = f"{login}/{repo}"
    if gh("repo", "view", full, "--json", "name", check=False).returncode != 0:
        if not a.create:
            sys.exit(f"{full} does not exist - add --create public|private")
        gh("repo", "create", repo, f"--{a.create}", "--description", cfg.get("description", ""))
    url = f"https://github.com/{full}"
    run(["git", "remote", "add", "origin", url + ".git"], cwd=out)
    # commits on the published repository that are not in this source (e.g. merged pull requests of contributors): a
    # normal push is rejected and a force-push would delete them - stop and say which they are
    if run(["git", "fetch", "-q", "origin", "main"], cwd=out, check=False).returncode == 0:
        remote_only = run(["git", "log", "--format=%h %an: %s", "HEAD..FETCH_HEAD"], cwd=out).stdout.strip()
        if remote_only:
            print(f"the published repository has commits that are not in {branch} (merged pull requests?):\n{remote_only}")
            if not a.force:
                sys.exit("nothing pushed: bring these commits into the source first (references/08-git-publishing.md, "
                         "'Accepting contributions'), then publish again")
            if not a.discard_remote_commits:
                sys.exit("nothing pushed: --force would DELETE the commits above; add --discard-remote-commits only if the "
                         "owner has agreed to lose them")
    print(f"[6] push to {url}{' (force)' if a.force else ''}")
    run(["git", "push", "-u", "origin", "main"] + (["--force"] if a.force else []), cwd=out, capture=False)
    print(f"\npublished {url} - main = {run(['git', 'rev-parse', '--short', 'HEAD'], cwd=out).stdout.strip()} (from {branch} {head}), pack {pack}")


if __name__ == "__main__":
    main()
