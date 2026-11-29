# 02 Data provenance: PUB / SEC / CALC / EST, sources, no invented data

## Tags

Every parameter, every input of every model and every number in the report carries one tag:

| Tag | Meaning | The note must say |
|---|---|---|
| `PUB` | published by the manufacturer (press kit, data sheet, technical paper by its engineers, service / training literature) | the source ID and where in it: `[S3] p. 12` |
| `SEC` | secondary sources only (spec databases, magazines, forums) - unconfirmed | the source IDs; two independent ones if possible |
| `CALC` | calculated in this project from other values | from what and where (`bore_dia - clearance`, `cycle.solve_rated()`) |
| `EST` | engineering estimate chosen here | why this value (precedent, rule of thumb, packaging limit) |

`scripts/params_audit.py` fails a parameter file with a missing tag, a PUB / SEC value without a cited source that
exists in the research log, or an EST / CALC value without a reason.

## Rules

- **Never invent proprietary data.** Internal dimensions of a real product are almost never public. Say so, estimate
  them as EST with a reason, and design them so the system works (a reconstruction that works is credible; a "copy" with
  made-up numbers is neither honest nor useful).
- **Prefer documented precedent over free choice.** A value carried over from a documented sibling design (same family,
  same manufacturer) is more traceable than a value picked to make the layout fit. Record both the precedent and the
  assumption that it carries over.
- **Cross-check derived quantities.** If bore, stroke and cylinder count are SEC and displacement is PUB, verify one
  against the other and record the deviation (0.001 % is a confirmation; 2 % is a conflict to resolve).
- **Conflicts between sources** go into the research log's conflict table with the adopted value and why.
- **Record what you searched and did not find.** It justifies every EST ("no public source for the valve lift; searched
  X, Y, Z").
- **Cite, never host.** Third-party documents (PDFs, scans, text extracts, images) may sit locally in
  `01_RESEARCH/sources/`, which is git-ignored and stripped from the published history by the publish script. The research
  log gives title, publisher, year, URL or library reference, and confidence (A manufacturer / B reputable secondary /
  C unverified).
- **Trademarks:** use names only to identify the system studied; put the independence note at the top of the README
  (template provided). No logos, no manufacturer drawings, no implied endorsement.
- **Model coefficients are data too.** A heat-transfer multiplier, a friction factor or a calibration factor is EST with
  its basis - and if it was tuned to hit a published target, say so (see 06-sanity-rules.md, circular validation).

## Case studies (worked example: the W16 reconstruction)

- **Displacement cross-check.** Bore x stroke 86 x 86 mm (SEC) gave 7,992.9 cm3 against the published 7,993 cm3
  (0.001 %), recorded as CALC verification in D-004.
- **Free choice replaced by family precedent.** The first VR row offset (15 mm) was a free choice to keep a solid web
  between bores (D-008). It was superseded by the 12.5 mm documented for the sibling engines of the same family (D-018),
  which also fixed the rod length through the documented pin stagger - fewer free parameters, more traceability.
- **A code comment claiming a calibration that was not true.** The cycle model said its heat-transfer multiplier was
  "calibrated to coolant heat of 0.4-0.5 x brake power"; the model actually gave 0.31. The claim was withdrawn (D-045) and
  the multiplier kept as EST with an uncertainty band. Comments are claims: check them like results.
- **A third-party document in the repository.** A copy of a manufacturer training document and its text extract were in
  `01_RESEARCH/sources/`. Before the first publish the folder was git-ignored, stripped from the whole history, and the
  document cited in the research log instead.
