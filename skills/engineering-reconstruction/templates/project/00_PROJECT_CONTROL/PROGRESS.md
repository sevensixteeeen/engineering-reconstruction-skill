# Progress - resume from here

_Last updated: {{DATE}}_

Read `EXECUTION_STRATEGY.md` and `DECISIONS.md` first. Run everything from the project root with `PYTHONPATH=src`.

Newest entry first. Each entry: what was done, what was VERIFIED (and how - command, record file), what is NOT verified,
what failed, what is next, and which steps wait for a decision of the user. Write numbers with the record they come from.

## {{DATE}} - project set up

- Folder skeleton, control documents, `params.py`, tool scripts in `tools/`.
- Verified: (nothing yet)
- Next: research log (`01_RESEARCH/RESEARCH_LOG.md`) and the reference specification.

## Regenerating

```
python tools/regen_runner.py stages.json --list
python tools/regen_runner.py stages.json            # from your own terminal, nothing heavy open, sleep off
python tools/regen_runner.py stages.json --from fe  # partial regeneration
```

## Cautions

- Any change to `params.py` invalidates the CAD cache and makes every result record stale (the report then says OPEN).
- Heavy jobs: one at a time; check `regen_logs/summary.json` (peak RAM per stage) before running two together.
