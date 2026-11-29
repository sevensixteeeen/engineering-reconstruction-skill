"""Master parameter set - the single source of truth for {{PROJECT_NAME}}.

Every value carries a provenance tag and a note:
    PUB   published by the manufacturer            -> note cites the source, e.g. "[S3] data sheet p. 4"
    SEC   secondary sources only (unconfirmed)     -> note cites the source(s)
    CALC  calculated in this project               -> note says from what / where (function name)
    EST   engineering estimate                     -> note says why this value

Units: mm, deg, kg, s, N, MPa, K unless the name says otherwise.  Do not type a master dimension anywhere else in the code
base (tools/params_audit.py finds repeated literals).  A value is changed only together with a DECISIONS.md entry.

The example values below (a shaft in a housing bore) make the template run end to end; replace them.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]        # project root (src/<pkg>/params.py)


class Params:
    def __init__(self):
        self._meta: dict[str, tuple[str, str, str]] = {}

    def add(self, name, value, unit, tag, note=""):
        if tag not in ("PUB", "SEC", "CALC", "EST"):
            raise ValueError(f"{name}: tag {tag!r} must be PUB, SEC, CALC or EST")
        if name in self._meta and self._meta[name][1] != "CALC":
            raise ValueError(f"parameter {name} defined twice")      # CALC values may be refined by a later solve step
        setattr(self, name, value)
        self._meta[name] = (unit, tag, note)

    def table(self, tags=None):
        for k, (unit, tag, note) in self._meta.items():
            if not tags or tag in tags:
                yield k, getattr(self, k), unit, tag, note

    def markdown(self, tags=None):
        out = ["| Parameter | Value | Unit | Tag | Note |", "|---|---|---|---|---|"]
        for k, v, unit, tag, note in self.table(tags):
            out.append(f"| `{k}` | {f'{v:.4g}' if isinstance(v, float) else v} | {unit} | {tag} | {note} |")
        return "\n".join(out)


P = Params()
a = P.add

# ------------------------------------------------------------------ reference values (published, fixed baseline)
# a("rated_power_kw", 100.0, "kW", "PUB", "[S1] manufacturer data sheet")

# ------------------------------------------------------------------ example geometry (replace)
a("housing_length", 120.0, "mm", "EST", "example: length of the housing block")
a("housing_width", 60.0, "mm", "EST", "example: square section of the housing")
a("bore_dia", 30.0, "mm", "EST", "example: housing bore")
a("shaft_clearance", 0.05, "mm", "EST", "example: diametral clearance, H7/g6-class fit")
a("shaft_dia", P.bore_dia - P.shaft_clearance, "mm", "CALC", "bore_dia - shaft_clearance")
a("shaft_length", 160.0, "mm", "EST", "example: shaft protrudes 20 mm at each end")
a("design_load_n", 20000.0, "N", "EST", "example: axial design load on the shaft end face")

# ------------------------------------------------------------------ acceptance criteria (decisions of the user)
# A criterion is a decision: until the user has decided it, keep it EST with "provisional - user decides (D-xxx open)"
# and the report says so.  Never write the user's name on a criterion they did not choose.
a("shaft_yield_factor_min", 1.5, "-", "EST", "example criterion: yield / nominal stress >= 1.5 - provisional, user decides (D-00x open)")

# ------------------------------------------------------------------ materials (cite data; hot strength where it matters)
MATERIALS = {
    # name: E MPa, nu, yield MPa, fatigue MPa (fully reversed, at temperature T_ref), T_ref degC, source
    "steel_42CrMo4_QT": dict(E=210e3, nu=0.29, yield_=750.0, fatigue=420.0, T_ref=20.0, source="EST - replace with a cited data sheet [S?]"),
}
