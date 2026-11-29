"""Regeneration runner: runs the stages of a project (analysis, CAD, checks, FE, renders, report) one process at a
time, each with its own log, and stops at the first stage that fails, so a later stage never runs on stale inputs.

Copy this file into the project's tools/ folder and describe the stages in a JSON file (template: stages.json):

    {
      "env": {"PYTHONPATH": "src"},
      "logs": "regen_logs",
      "stages": [
        {"name": "params",  "args": ["-m", "mypkg.params"]},
        {"name": "cad",     "args": ["-m", "mypkg.cad.build"], "min_free_gb": 2},
        {"name": "fe_part", "args": ["-m", "mypkg.fe", "part"], "min_free_gb": 6},
        {"name": "ffmpeg",  "exec": ["ffmpeg", "-version"]}
      ]
    }

"args" runs with the same Python interpreter as this runner; "exec" runs any program.  Paths are relative to the folder
that holds the JSON file (the project root).

What it records: every run gets its own folder logs/<run_id>/ with one log per stage and summary.json (rewritten after
every stage: command, exit code, minutes, peak RAM of the whole process tree - needs psutil, otherwise null - free RAM
before the stage, git commit with '+uncommitted' if the tree is dirty); logs/summary.json is a copy of the latest run and
logs/history.jsonl gets one line per run, so a partial run never loses the figures of the full run.  "complete": true
only when every selected stage exited 0.

Per-stage options: "min_free_gb" (refuse to START the stage with less free RAM), "max_gb" (KILL the stage when its
process tree grows beyond this - min_free_gb alone cannot stop a stage that starts fine and then pages), "timeout_min".

    python tools/regen_runner.py stages.json                 # all stages
    python tools/regen_runner.py stages.json --list          # show the stages and exit
    python tools/regen_runner.py stages.json --from fe_part  # partial regeneration: this stage and every later one
    python tools/regen_runner.py stages.json --only cad --only render

Exit codes: 0 all selected stages exited 0 (the stages ran - the report's statuses are a separate question); the failing
stage's exit code (or 1) if one failed; 4 a stage was refused because less RAM was free than its min_free_gb; 5 another
run holds the lock; 6 a stage was killed by its max_gb or timeout_min.  Run it from your own terminal (not as a background job of an assistant session), with nothing else heavy
open.  On Windows the runner asks the OS not to sleep while it runs (SetThreadExecutionState - no setting is changed and
the request ends with the process); on macOS wrap it in `caffeinate -i`, on Linux in `systemd-inhibit`.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

try:
    import psutil  # optional: peak RAM and free-RAM checks
except ImportError:  # pragma: no cover
    psutil = None


def keep_awake(on: bool) -> None:
    """Windows only: ask the OS not to sleep while this process runs.  The request ends with the process."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception as e:  # pragma: no cover
        print(f"note: could not request keep-awake ({e!r}); switch sleep off for this run", flush=True)


def free_gb():
    return None if psutil is None else psutil.virtual_memory().available / 2**30


def git_commit(root: Path):
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=root, capture_output=True, text=True).stdout.strip()
        return (r.stdout.strip() + ("+uncommitted" if dirty else "")) if r.returncode == 0 else None
    except OSError:
        return None


def pid_alive(pid: int) -> bool:
    if psutil is not None:
        return psutil.pid_exists(pid)
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    return True  # cannot tell without psutil on Windows: assume alive (delete the lock file by hand if stale)


def tail(path: Path, n=25) -> str:
    try:
        return "".join(path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)[-n:])
    except OSError:
        return ""


def run_stage(i, st, root, logs, py, env, summary, write):
    name = st["name"]
    cmd = ([py] + list(st["args"])) if "args" in st else list(st["exec"])
    log = logs / f"{i:02d}_{name}.log"
    need = st.get("min_free_gb")
    avail = free_gb()
    rec = dict(stage=name, cmd=cmd, started=_dt.datetime.now().isoformat(timespec="seconds"),
               free_gb_before=None if avail is None else round(avail, 2), min_free_gb=need, log=str(log.relative_to(root)))
    if need and avail is not None and avail < need:
        rec.update(exit=None, refused=f"only {avail:.1f} GB free, stage needs {need} GB - close other programs and re-run with --from {name}")
        summary["stages"].append(rec)
        write()
        print(f"REFUSED {name}: {rec['refused']}", flush=True)
        sys.exit(4)
    if need and avail is None:
        print(f"note: psutil not installed - cannot check the {need} GB free-RAM requirement of {name}", flush=True)
    print(f"[{time.strftime('%H:%M:%S')}] {i:02d} {name}: {' '.join(cmd)}", flush=True)
    t0, peak, killed = time.time(), 0, None
    timeout, cap = st.get("timeout_min"), st.get("max_gb")
    with open(log, "w", encoding="utf-8") as fh:
        fh.write(f"# {' '.join(cmd)}\n# started {rec['started']}, free RAM {rec['free_gb_before']} GB\n")
        fh.flush()
        p = subprocess.Popen(cmd, cwd=root, env=env, stdout=fh, stderr=subprocess.STDOUT)
        pp = psutil.Process(p.pid) if psutil is not None else None
        while p.poll() is None:
            if pp is not None:
                try:
                    rss = pp.memory_info().rss + sum(c.memory_info().rss for c in pp.children(recursive=True))
                    peak = max(peak, rss)
                except psutil.Error:
                    pass
                if cap and peak > cap * 2**30:
                    killed = f"RAM cap: peak {peak / 2**30:.2f} GB > max_gb {cap}"
            if timeout and time.time() - t0 > timeout * 60:
                killed = f"timeout_min {timeout} exceeded"
            if killed:
                for c in (pp.children(recursive=True) if pp is not None else []):
                    try:
                        c.kill()
                    except psutil.Error:
                        pass
                p.kill()
                fh.write(f"\nKILLED by regen_runner: {killed}\n")
                break
            time.sleep(1.0)
        code = p.wait()
    if killed:
        code = 6
    rec.update(exit=code, minutes=round((time.time() - t0) / 60, 2), peak_gb=round(peak / 2**30, 2) if pp is not None else None,
               killed=killed)
    if pp is not None and avail is not None and peak / 2**30 > 0.9 * avail:
        rec["paging_risk"] = f"peak {peak / 2**30:.2f} GB was > 90 % of the {avail:.2f} GB free at the start - set min_free_gb / max_gb"
        print(f"           WARNING {rec['paging_risk']}", flush=True)
    summary["stages"].append(rec)
    write()
    print(f"           exit {code}, {rec['minutes']} min, peak {rec['peak_gb']} GB" + (f"  KILLED ({killed})" if killed else ""), flush=True)
    if code != 0:
        print(f"STOPPED at {name} - nothing after it was run.  Last lines of {log}:\n{tail(log)}", flush=True)
        summary["stopped_at"] = name
        write()
        sys.exit(code if isinstance(code, int) and 0 < code < 256 else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("config", help="stages JSON file (its folder is the project root)")
    ap.add_argument("--from", dest="start", help="start at this stage (partial regeneration)")
    ap.add_argument("--only", action="append", help="run only these stages (repeatable), in config order")
    ap.add_argument("--list", action="store_true", help="list the stages and exit")
    ap.add_argument("--logs", help="log folder (default: config 'logs' or regen_logs)")
    a = ap.parse_args()

    cfg_path = Path(a.config).resolve()
    root = cfg_path.parent
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    stages = cfg["stages"]
    names = [s["name"] for s in stages]
    if len(set(names)) != len(names):
        sys.exit(f"duplicate stage names in {cfg_path}")
    for s in stages:
        if ("args" in s) == ("exec" in s):
            sys.exit(f"stage {s['name']}: give exactly one of 'args' (python) or 'exec' (program)")
    if a.list:
        for i, s in enumerate(stages, 1):
            print(f"{i:02d} {s['name']:24s} {' '.join(s.get('args') or s.get('exec'))}" + (f"   (min_free_gb {s['min_free_gb']})" if s.get("min_free_gb") else ""))
        return
    sel = list(enumerate(stages, 1))
    if a.start:
        if a.start not in names:
            sys.exit(f"--from {a.start}: no such stage ({', '.join(names)})")
        sel = sel[names.index(a.start):]
    if a.only:
        bad = set(a.only) - set(names)
        if bad:
            sys.exit(f"--only: no such stage {sorted(bad)}")
        sel = [(i, s) for i, s in sel if s["name"] in a.only]

    base_logs = (root / (a.logs or cfg.get("logs", "regen_logs"))).resolve()
    base_logs.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d_%H%M%S")
    logs = base_logs / run_id                        # one folder per run: a partial run never overwrites a full run's logs
    lock = base_logs / "RUNNING.lock"
    if lock.exists():
        try:
            pid = int(lock.read_text().split()[0])
        except (ValueError, IndexError):
            pid = -1
        if pid > 0 and pid_alive(pid):
            print(f"another regeneration (pid {pid}) holds {lock} - one heavy job at a time", flush=True)
            sys.exit(5)
    lock.write_text(f"{os.getpid()} {_dt.datetime.now().isoformat(timespec='seconds')}\n")
    logs.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ, PYTHONUNBUFFERED="1")
    for k, v in (cfg.get("env") or {}).items():
        env[k] = os.pathsep.join(str((root / p).resolve()) for p in v.split(os.pathsep)) if k == "PYTHONPATH" else str(v)
    py = cfg.get("python") or sys.executable
    summary = dict(run_id=run_id, config=str(cfg_path.name), started=_dt.datetime.now().isoformat(timespec="seconds"),
                   git=git_commit(root), python=py, selected=[s["name"] for _, s in sel], partial=bool(a.start or a.only),
                   stages=[], complete=False)

    def write():
        text = json.dumps(summary, indent=1)
        (logs / "summary.json").write_text(text, encoding="utf-8")
        (base_logs / "summary.json").write_text(text, encoding="utf-8")        # copy of the latest run

    def history():
        row = dict(run_id=run_id, git=summary["git"], selected=summary["selected"], complete=summary["complete"],
                   stopped_at=summary.get("stopped_at"),
                   stages={r["stage"]: dict(exit=r.get("exit"), minutes=r.get("minutes"), peak_gb=r.get("peak_gb")) for r in summary["stages"]})
        with open(base_logs / "history.jsonl", "a", encoding="utf-8") as fh:   # one line per run: peaks are never lost
            fh.write(json.dumps(row) + "\n")

    write()
    keep_awake(True)
    try:
        for i, st in sel:
            run_stage(i, st, root, logs, py, env, summary, write)
        summary["complete"] = True
        summary["finished"] = _dt.datetime.now().isoformat(timespec="seconds")
        write()
        print(f"[{time.strftime('%H:%M:%S')}] all {len(sel)} selected stages exited 0 - {logs / 'summary.json'}\n"
              "           (exit 0 means the stages ran; the report's statuses may still be OPEN or PARTIAL - read them)", flush=True)
    finally:
        history()
        keep_awake(False)
        try:
            lock.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
