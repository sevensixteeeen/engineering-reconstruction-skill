# 09 Reporting: evidence records, no stale numbers, assumptions / method / limitations

## Rules

1. **Every number in a generated report comes from a result record**, read and checked at generation time
   (`scripts/evidence.py`): the record exists, is valid (not `_FAILED`), is complete (`meta.complete`), is converged where
   that matters, and was made from the **current inputs** (its provenance digest matches the params and sources now).
2. **Otherwise the report prints "not evaluated - OPEN (<reason>)"** - never an older number, never a number typed into
   the generator. `evidence.fmt(ev, "results.peak_MPa", "{:.0f} MPa")` does this.
3. **Statuses are computed** (COMPLETE / PARTIAL / UNVERIFIED / NOT ASSESSABLE / OPEN, see 01-project-setup.md) with
   `evidence.status_of(ev, meets=...)`, never typed by hand: missing / failed / stale -> OPEN; incomplete, unconverged or
   targeted -> UNVERIFIED; criterion missed -> PARTIAL; a method that cannot decide -> NOT ASSESSABLE
   (`assessable=False`).
4. **Criteria are decisions of the user**, kept as tagged values in `params.py`; while they are provisional the report
   says so next to the criterion.
5. **Every result states its assumptions, method and limitations** next to the number (the FE record carries them; the
   report prints them), and its evidence file, input digest and commit. Artefacts (singular peaks) are labelled.
6. **Report the bad news with the same prominence as the good**: open items, clashes left, criteria missed, NOT
   ASSESSABLE verdicts - in the summary, not only in an appendix. List every clash, not the first 25.
7. **Numbers in chat and in commit messages are read from the records**, not from memory.
8. Keep superseded results as evidence with a clear name (`*_before_fix_<date>.json`) and say in the report what changed
   and by how much.

## Producing and reading records

Input lists live once, in `src/<pkg>/inputs.py` (template): `GEOMETRY` for the CAD and interference results, `FE` for FE
cases. List what a result really depends on - too little and a stale result passes, too much and every edit makes
everything stale.

```python
from evidence import stamp, load, fmt, status_of
rec = stamp(dict(status="valid", results=..., method=..., assumptions=[...], limitations=[...]), ROOT, inputs.FE)
ev = load("08_SIMULATIONS/fea/rod.json", ROOT, inputs.FE)
print(fmt(ev, "results.peak_MPa", "{:.0f} MPa"))        # 412 MPa  |  not evaluated - OPEN (stale: ... - re-run)
conv = load("08_SIMULATIONS/fea/conv_fillet.json", ROOT, inputs.FE, require_converged="verdict")   # convergence record
```

`stamp` refuses a missing input file (a typo must not give a plausible digest) and records the commit with
`+uncommitted` when the tree is dirty. The interference checker stamps with `--stamp-inputs-from <pkg>.inputs:GEOMETRY`.

Before you write a summary, list every record:

```
python src/<pkg>/evidence.py check "08_SIMULATIONS/fea/*.json" --inputs-from <pkg>.inputs:FE
python src/<pkg>/evidence.py check 06_ASSEMBLIES/interference_report.json --inputs-from <pkg>.inputs:GEOMETRY
```

## What the report stage writes

The template `report.py` writes `12_FINAL_REPORT/REPORT.md` and replaces the generated acceptance block in
`02_ENGINEERING_REQUIREMENTS/REQUIREMENTS_AND_ACCEPTANCE.md` (between the `acceptance:begin` / `acceptance:end`
markers). It exits 0 when it has written them, whatever the statuses; `--strict` exits 2 if any row is not COMPLETE
(use it as a release gate, not in the everyday chain).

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
stale record (edit a parameter), an unconverged series and an incomplete interference report - each must come out OPEN
or UNVERIFIED with the right reason, and no number from it may appear.

## Case studies (worked example: the W16 reconstruction)

- **Stale evidence rejected.** The piston hot-fatigue record is evaluated on one particular piston FE run; the report
  generator compares the record's reproduced peak with the current piston FE record and prints "not evaluated - OPEN"
  when they belong to different runs.
- **Incomplete check flagged.** After the interference worker fix, the generator says the interference check is
  incomplete whenever `meta.complete` is false (UNVERIFIED in this skill's words), and lists every static clash instead
  of the first 25.
- **Reframed verdict, numbers kept.** "FAILS hot fatigue" became "NOT ASSESSABLE with public data - OPEN" with every number
  kept and the reason stated (06-sanity-rules.md).
- **Before / after published.** The crank FE correction is reported with before -> after values for every affected
  quantity and the pre-fix records kept as evidence.
