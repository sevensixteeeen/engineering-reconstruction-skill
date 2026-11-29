# 07 Heavy jobs on a consumer PC

Contents: RAM budgeting · where to run long jobs · the regeneration runner · partial regeneration · logs · case studies

## RAM budgeting

- Measure, do not guess: run one instance of each heavy step once and read its peak RAM (`regen_runner` writes
  `peak_gb` per stage to `regen_logs/summary.json`, whole process tree).
- Budget = sum of what runs at the same time x 1.15 + a reserve (1.5 GB) <= RAM free with everything else closed. Paging
  does not crash a solve; it makes it several times slower, which on a 2-hour job is worse.
- Parallel workers each hold a full model: workers = floor((free - reserve) / (1.15 x one build)). The interference
  checker reduces its workers to fit when given `--ram-per-worker-gb`.
- One heavy job at a time. Close browsers, IDE indexers and other notebooks during the run.
- Put `min_free_gb` AND `max_gb` on heavy stages in `stages.json`. `min_free_gb` refuses to START a stage with too little
  free RAM (exit 4 - re-run with `--from <stage>` after closing programs); it cannot stop a stage that starts fine and
  then grows into paging. `max_gb` kills the stage when its process tree grows beyond the cap (exit 6). The runner also
  warns ("paging_risk") when a stage peaked above 90 % of the RAM that was free when it started.
- Size the job from measured figures BEFORE running it (05-fe-discipline.md has solver figures); a smoke test on a
  coarser mesh first gives the real per-dof figure for your model.
- Reduce memory before buying time: iterative solvers, element-block assembly, coarser standard meshes with local
  refinement, symmetry, smaller slices (as long as the load path stays complete).

## Where to run long jobs

"Long" means expected to take more than about 10 minutes, or to need more than half of the free RAM. Smoke tests,
coarse runs and short stages the assistant runs itself; long ones go to the user:

- **From the user's own terminal**, not as a background job of an assistant session: an idle session may stop background
  processes when memory runs low, and a closed laptop lid ends everything. Give the user the exact command, the expected
  duration and RAM, and what to check afterwards.
- **Sleep off** for the run. On Windows the runner requests "system required" for its own lifetime
  (SetThreadExecutionState - no setting is changed); on macOS use `caffeinate -i`, on Linux `systemd-inhibit`. Also
  check the lid-close action on laptops; that is the user's setting to change, not the tool's.
- **Unbuffered output** (`PYTHONUNBUFFERED=1`, `flush=True`): a log that stops 40 minutes before the crash is useless.
- Every long job writes its own log file; never rely on console output or on redirection someone may forget.

## The regeneration runner (`scripts/regen_runner.py`)

```
python tools/regen_runner.py stages.json --list
python tools/regen_runner.py stages.json                     # all stages
python tools/regen_runner.py stages.json --from fe           # partial: this stage and everything after it
python tools/regen_runner.py stages.json --only cad --only report
```

- One process per stage, in order; every run in its own folder `regen_logs/<run_id>/` (per-stage logs `NN_<stage>.log`
  and `summary.json`, rewritten after every stage: command, exit code, minutes, peak RAM, free RAM before, git commit with
  `+uncommitted` when the tree is dirty, `complete`); `regen_logs/summary.json` is a copy of the latest run and
  `regen_logs/history.jsonl` keeps one line per run, so a partial run never loses the full run's peaks.
- Exit 0 means the stages ran; the statuses in the report are a separate question (the report's `--strict` turns
  anything not COMPLETE into exit 2 for a release gate).
- **Stops at the first failing stage** and prints the tail of its log, so later stages never run on stale inputs.
- A lock file prevents two runs at once (exit 5).
- Optional `timeout_min` per stage kills and FAILS the stage loudly - it never returns a partial result as success.

## Partial regeneration

After a local change, regenerate only what depends on it: the stages from the first affected one (`--from`), or a
dedicated short stages file (e.g. `stages_crank_fix.json` with reports, assembly, export, crank FE, targeted checks,
docs). Name it after the decision it serves and keep it in git - it documents what was re-run. A targeted check is
followed by the full check before a release (04-verification-interference.md).

## Before you start a long run

1. Commit (and tag if it is a milestone) - the run's records then point to a commit.
2. Smoke-test every stage on a coarse / tiny setting first (minutes), including the report stage reading the outputs.
3. Check free RAM and disk, close programs, sleep off.
4. Tell the user: command, duration, RAM, what to check when it finishes, what to send back.

## Case studies (worked example: the W16 reconstruction, and this skill's own test)

- **A smoke test that tripled its RAM budget.** In the fresh-session test of this skill, a first "small" FE run of a
  connecting rod (21,498 P2 tets, 109k dof, direct solver) peaked at 3.48 GB against a 1.5 GB budget; the runner's
  per-stage peak exposed it. A coarser mesh with PCG ran in 1.02 GB. Hence `max_gb` and the solver figures in 05.
- **Paging tripled a solve.** The piston FE needs about 10 GB of a 15.6 GB machine. One run was stopped by a low-memory
  guard; a re-run with other programs open took 8,411 s instead of 2,708 s. Heavy runs moved to the user's terminal with
  nothing else open.
- **A log that was never written.** An invalid piston run left no log: the run printed to the console and no code wrote
  a log file. The runner now writes every stage's log itself.
- **Worker count from measured peaks.** The full regeneration (about 16 h) chose 1-3 kinematic interference workers from
  the measured peak of one assembly build times the worker count plus a 1.5 GB reserve, recorded in the summary.
- **Partial regeneration after a fix.** After the crank FE correction only the dependent stages were re-run
  (crank FE 59.5 min, convergence 249 min, both exit 0) from a dedicated stages file, instead of the 16-hour chain.
- **Memory of the solver path.** The one-block stiffness assembly needed about 40 kB per P2 tet (235k tets -> ~9.5 GB);
  assembling in blocks of 20,000 elements gave identical results (6e-12) with a fraction of the memory.
