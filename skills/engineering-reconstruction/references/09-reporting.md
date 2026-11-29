# 09 Reporting: evidence records, no stale numbers, assumptions / method / limitations

## Rules

1. **Every number in a generated report comes from a result record**, read and checked at generation time
   (`scripts/evidence.py`): the record exists, is valid (not `_FAILED`), is complete (`meta.complete`), is converged where
   that matters, and was made from the **current inputs** (its provenance digest matches the params and sources now).
2. **Otherwise the report prints "not evaluated - OPEN (<reason>)"** - never an older number, never a number typed into
   the generator. `evidence.fmt(ev, "results.peak_MPa", "{:.0f} MPa")` does this.
3. **Statuses are computed** (COMPLETE / PARTIAL / UNVERIFIED / NOT ASSESSABLE / OPEN, see 01-project-setup.md) from the
   records with `evidence.status()`, never typed by hand. A targeted or incomplete check is UNVERIFIED; a method that
   cannot decide is NOT ASSESSABLE.
4. **Every result states its assumptions, method and limitations** next to the number (the FE record carries them; the
   report prints them). Artefacts (singular peaks) are labelled as such.
5. **Report the bad news with the same prominence as the good**: open items, clashes left, criteria missed, NOT
   ASSESSABLE verdicts - in the summary, not only in an appendix. List every clash, not the first 25.
6. **Numbers in chat and in commit messages are read from the records**, not from memory.
7. Keep superseded results as evidence with a clear name (`*_before_fix_<date>.json`) and say in the report what changed
   and by how much.

## Producing records

```python
from evidence import stamp
rec = stamp(dict(status="valid", results=..., method=..., assumptions=[...], limitations=[...]), ROOT, INPUTS)
```

`INPUTS` lists the files and folders the result depends on (params, the CAD modules, the case code). The interference
checker stamps its report with `--stamp-inputs`. Then:

```python
ev = load("08_SIMULATIONS/fea/rod.json", ROOT, INPUTS, require_converged="convergence")
print(fmt(ev, "results.peak_MPa", "{:.0f} MPa"))        # 412 MPa  |  not evaluated - OPEN (stale: ... - re-run)
```

`python src/<pkg>/evidence.py check "08_SIMULATIONS/fea/*.json" --inputs src/<pkg>/params.py src/<pkg>/cad.py` lists
every record as OK / OPEN / FAIL - run it before you write a summary.

## Report structure (suggested)

1. Title, independence note, generation date and commit.
2. Status summary: acceptance table (generated) and the open items.
3. Architecture and reference specification (parameters table from `P.markdown()`, tags visible).
4. One section per analysis: result, method, inputs and their tags, boundary conditions, mesh / convergence, hand check,
   artefacts, assumptions, limitations, evidence file.
5. Verification: interference (complete?, pairs checked of candidates, states, clashes listed, watches).
6. Limitations of the whole package and future work.

## Test the report generator itself

Before trusting the generator, run it on a scratch copy of the evidence with: a missing record, a `_FAILED` record, a
stale record (edit a parameter), an unconverged series and an incomplete interference report - every one must come out
OPEN with the right reason.

## Case studies (worked example: the W16 reconstruction)

- **Stale evidence rejected.** The piston hot-fatigue record is evaluated on one particular piston FE run; the report
  generator compares the record's reproduced peak with the current piston FE record and prints "not evaluated - OPEN"
  when they belong to different runs.
- **Incomplete check flagged.** After the interference worker fix, the generator prints "NOT VERIFIED - interference check
  incomplete" whenever `meta.complete` is false, and lists every static clash instead of the first 25.
- **Reframed verdict, numbers kept.** "FAILS hot fatigue" became "NOT ASSESSABLE with public data - OPEN" with every number
  kept and the reason stated (06-sanity-rules.md).
- **Before / after published.** The crank FE correction is reported with before -> after values for every affected
  quantity and the pre-fix records kept as evidence.
