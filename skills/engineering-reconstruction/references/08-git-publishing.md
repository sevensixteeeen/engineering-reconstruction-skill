# 08 Git and publishing

Contents: commits · large files · monorepos · the publish script · what the checks catch · case studies

## Commits

- **Commit (and tag at milestones) before a change** - before a geometry change, before a long run, before a publish.
  The tag is the rollback point and the baseline for comparisons ("before D-041": tag `pre-D041`).
- One decision per commit where possible; the message names it ("feat(proj): D-048 semicircular relief groove").
- Commit the result records with the code that produced them; the record's provenance then points at a real commit.
- Ask before committing in someone else's repository layout, and never commit their unrelated changes.

## Large and generated files

- Keep large generated exports (STEP assemblies, STL / 3MF sets, videos at full resolution, caches, logs) **out of git**:
  `.gitignore` them from the first commit and regenerate them. GitHub refuses files over 100 MB and warns above 50 MB.
- Once a large file is in a commit, ignoring it later does not remove it from history: the publish script strips it from
  the published history, but the local history still carries it.
- Commit small generated evidence (JSON records, reports, PNG views, drawings) - they are what a reader checks.
- STEP files carry a time stamp in their header, so every regeneration changes every STEP file. Commit component STEP
  only at milestones (or keep BREP + regeneration as the record); the template `.gitattributes` marks them `-diff`.
- The template `.gitattributes` stores text with LF on every platform (no CRLF churn or warnings on Windows).

## Licence

Choosing the licence is the owner's decision; record it in DECISIONS.md and add LICENSE at the project root before the
first publish. Code (MIT, Apache-2.0) and documents / models (CC-BY-4.0) may differ. No LICENSE means all rights
reserved - say so if that is the choice. The publish script warns when LICENSE is missing.

## Monorepos: scoped commits

When the project lives in a larger repository with unrelated work in progress:

```
git switch -c <project-branch>                 # keeps the index and working tree as they are
git add <project-folder>
git commit -m "..." -- <project-folder>        # commits ONLY that path; other staged changes stay staged
git show --stat HEAD                           # verify: only files under <project-folder>
git diff --cached --name-only                  # verify: the other staged entries are still there
```

## The publish script (`scripts/publish_split.py`)

Publishes the **committed** history of one branch (never the working tree) as its own repository:

```
python tools/publish_split.py publish.json                          # dry run: build + verify, prints the folder
python tools/publish_split.py publish.json --push --create public   # first publish - only after the owner says so
python tools/publish_split.py publish.json --push                   # later re-publish (fast-forward)
```

Steps: fresh clone of the branch (`branch` in publish.json; default: the current branch - set it in a monorepo) -> keep
only the project folder with its history (`git filter-repo --subdirectory-filter`) -> strip configured paths (exports,
`01_RESEARCH/sources/`, environments, caches, logs) and every blob larger than `max_mb` MiB (listed as it strips them) ->
replace local absolute paths (project, repository, home folder - in every spelling: `C:\Users\x`, `C:/Users/x`,
JSON-escaped, Git-Bash `/c/Users/x`, WSL `/mnt/c/Users/x`, any letter case) and configured strings in every commit ->
rewrite all commit e-mails to the GitHub noreply address of the logged-in `gh` account -> verify -> push only with
`--push`. The commit author / committer NAME is kept as committed unless `author_name` (publish.json) or
`--author-name` is given - whether a real name or a handle appears on the public commits is the owner's decision; ask.
(`replace` rewrites file contents only, never commit metadata.)

`replace` in publish.json is for non-secret strings only - the config is committed. A secret that reached the history
must be **revoked first** (assume it is leaked); then remove it with `--replace-file <file outside the repository>`
(lines `literal==>new` or `regex:...==>new`).

Verification refuses (exit 1, nothing pushed) on: any blob > `max_mb`; any stripped path or sensitive file name (`.env`,
keys, credentials, `settings.local.json`) anywhere in history; any token / key pattern in any revision (lines carrying
the marker `publish-scan: allow` are skipped - use it only for documentation that must show a pattern); the home path in
any revision; any other e-mail left. It warns if README.md or LICENSE is missing.

The rewrite is deterministic, so re-publishing after new commits is a fast-forward push; `--force` only after changing the
strip list (a rewrite of the published history) - and only with the owner's agreement.

**Always run the dry run first, show the user the summary (commits, files, largest blobs, "verification passed"), and
ask before `--push`.** Creating a public repository is an outward-facing, hard-to-undo step.

Requirements: git, `git-filter-repo` (pip / uv) in the interpreter that runs the script, and `gh auth login` for the
noreply address and the push.

## Accepting contributions

A public repository lets anyone fork it, open issues and send pull requests; the owner reviews and merges. Add a
CONTRIBUTING.md (what fits, the ground rules - no proprietary data, no third-party documents - and the checks to run), a
pull-request template that asks what was and was NOT tested, and a CI workflow that runs the self-tests and the example
chain on every pull request.

The publish script rewrites history from the source repository, so a merged pull request exists only on the published
repository. Before pushing, the script fetches the published `main`; if it has commits the source does not, it lists
them and stops - a normal push would be rejected, and `--force` would delete the contributors' work (it then also needs
`--discard-remote-commits`, which is only for the owner's explicit agreement). Pick one way of working once
contributions start:

1. **The published repository becomes the source** (recommended for an active public project): clone it, work there,
   push normally; stop publishing from the monorepo (keep its folder as the frozen origin or remove it).
2. **The monorepo stays the source**: bring each merged pull request back into the project folder (apply the PR's diff,
   commit it with the contributor credited, e.g. a `Co-authored-by:` trailer), then publish. The rewritten history then
   differs from the merged one, so the published history needs a rewrite - only with the owner's agreement and with the
   contributors told. This does not scale beyond occasional contributions.

## Case studies (worked example: the W16 reconstruction)

- **Exports inside an old commit.** The STEP / STL export folders were git-ignored after a milestone, but they were still
  inside that milestone commit (the master STEP alone was 186.6 MB). The first publish needed the strip step for the whole
  history.
- **A third-party document.** A manufacturer training document and its text extract sat in `01_RESEARCH/sources/`; the
  folder is git-ignored, stripped from history, and the document is cited in the research log.
- **A local path in a generated file.** The HTML report carried a local `<base href>` with the home folder; the path
  replacement and the home-path check caught this class of leak, and the generator was fixed.
- **Committed history only.** Uncommitted work is listed as a note and not published - a publish never ships something
  that is not in a commit.
- **A path spelling the check did not know.** In the fresh-session test of this skill, a committed log line with the
  Git-Bash form of the home folder (`/c/Users/<name>/...`) passed the first version of the verifier, which knew only the
  Windows spellings. The script now replaces and checks every spelling, case-insensitively.
