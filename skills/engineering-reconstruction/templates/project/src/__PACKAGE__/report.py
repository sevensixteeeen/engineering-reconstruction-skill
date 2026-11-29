"""Report generator: writes 12_FINAL_REPORT/REPORT.md from the evidence records ONLY.  A number appears only if its record
is valid, complete, converged where required and made from the current inputs; otherwise the text says
"not evaluated - OPEN (<reason>)".  Statuses come from evidence.status(), never typed by hand.

    python -m {{PACKAGE}}.report
"""
from __future__ import annotations

import datetime as _dt
import os

from .evidence import fmt, load, status
from .params import P, ROOT

GEOMETRY = ["src/{{PACKAGE}}/params.py", "src/{{PACKAGE}}/cad.py", "src/{{PACKAGE}}/model.py"]
FE_INPUTS = ["src/{{PACKAGE}}/params.py", "src/{{PACKAGE}}/cad.py", "src/{{PACKAGE}}/fe_case.py"]


def section(title, ev, lines):
    out = [f"## {title}", ""]
    if not ev.ok:
        return out + [f"not evaluated - OPEN ({ev.reason})", ""]
    r = ev.record
    out += lines
    for k, head in (("method", "Method"), ("boundary_conditions", "Boundary conditions")):
        if r.get(k):
            out += [f"**{head}:** {r[k]}", ""]
    for k, head in (("assumptions", "Assumptions"), ("artefacts", "Artefacts (not material stresses)"), ("limitations", "Limitations")):
        if r.get(k):
            out += [f"**{head}:**", ""] + [f"- {x}" for x in r[k]] + [""]
    return out


def main():
    ic = load("06_ASSEMBLIES/interference_report.json", ROOT, GEOMETRY, require_complete="meta.complete")
    fe = load("08_SIMULATIONS/fea/shaft_axial.json", ROOT, FE_INPUTS)
    clashes = len(ic.record.get("clashes", [])) + len(ic.record.get("watch_violations", [])) if ic.ok else None
    targeted = bool(ic.ok and ic.record["meta"].get("targeted"))
    rows = [
        ("Assembly free of unintended interference (static + motion)",
         status(ic.ok, meets=(clashes == 0) if ic.ok else None, verified=not targeted),
         (f"{fmt(ic, 'meta.static_candidates', '{} static pairs')}, {fmt(ic, 'meta.kinematic_states', '{} states')}, "
          f"{clashes} clash pairs / watch violations" + (" (targeted check only)" if targeted else "")) if ic.ok else fmt(ic, "meta")),
        ("Shaft axial stress within yield with factor >= 1.5",
         status(fe.ok, meets=(fe.record["results"]["yield_factor_nominal"] >= 1.5) if fe.ok else None),
         f"yield factor {fmt(fe, 'results.yield_factor_nominal', '{:.2f}')}" if fe.ok else fmt(fe, "results")),
    ]
    md = [f"# {{PROJECT_NAME}} - engineering report", "",
          "> Independent reconstruction from public data. Not manufacturer data. Not released for manufacture.", "",
          f"_Generated {_dt.date.today().isoformat()} from the evidence records; numbers that are not backed by a valid, current record "
          "are shown as OPEN._", "",
          "## Acceptance", "", "| Criterion | Status | Evidence |", "|---|---|---|"]
    md += [f"| {c} | {s} | {e} |" for c, s, e in rows] + [""]
    md += section("Interference", ic, [
        f"Static: {fmt(ic, 'meta.static_decided')} of {fmt(ic, 'meta.static_candidates')} candidate pairs decided; "
        f"kinematic: {fmt(ic, 'meta.kinematic_states')} states.", ""]
        + ([f"- CLASH {c['pair']}: max {c['max_mm3']} mm3 ({', '.join(c['phase'])})" for c in ic.record.get("clashes", [])] if ic.ok else [])
        + ([f"- WATCH {w['label']}: {w.get('distance_mm')} mm at {w['state']}" for w in ic.record.get("watch_violations", [])] if ic.ok else []) + [""])
    md += section("FE - shaft under axial load", fe, [
        f"- Nominal stress {fmt(fe, 'results.nominal_MPa', '{:.1f} MPa')}; FE mid-length {fmt(fe, 'results.mid_mean_MPa', '{:.1f} MPa')}",
        f"- Peak {fmt(fe, 'results.peak_MPa', '{:.1f} MPa')} (see artefacts), p99.9 {fmt(fe, 'results.p999_MPa', '{:.1f} MPa')}",
        f"- End shortening {fmt(fe, 'results.end_shortening_mm', '{:.4f} mm')}", ""])
    md += ["## Parameters", "", P.markdown(), ""]
    out = os.path.join(ROOT, "12_FINAL_REPORT", "REPORT.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
    for c, s, e in rows:
        print(f"{s:14s} {c}")
    print("wrote", out)


if __name__ == "__main__":
    main()
