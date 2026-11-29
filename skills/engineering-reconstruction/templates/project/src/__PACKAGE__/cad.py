"""Component CAD (build123d).  Every dimension comes from params.P; every part is checked to be ONE valid solid before it
is exported.  Run:  python -m {{PACKAGE}}.cad   (writes STEP + BREP to 05_COMPONENT_CAD, STL to 14_EXPORTS_STL_3MF and
06_ASSEMBLIES/assembly_summary.json).

Kernel habits that save hours (OpenCascade):
  - cut features one at a time and check validity after each cut; one huge fused tool fails or segfaults;
  - avoid exactly tangent / coincident faces between a tool and the part (equal radii, flush faces): offset by ~0.05 mm;
  - after any change, print volume and mass per part and compare with the previous build.
"""
from __future__ import annotations

import json
import os

from build123d import Align, Box, Cylinder, Pos, Rot, export_brep, export_step, export_stl

from .cache import cached
from .params import P, ROOT

DENSITY = {"steel": 7.85e-6, "aluminium": 2.70e-6}      # kg/mm3 (EST, typical values)


def housing():
    def build():
        body = Box(P.housing_length, P.housing_width, P.housing_width, align=(Align.MIN, Align.CENTER, Align.CENTER))
        bore = Rot(0, 90, 0) * Cylinder(P.bore_dia / 2, P.housing_length + 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
        return body - Pos(P.housing_length / 2, 0, 0) * bore
    return cached("housing", build, files=["cad.py"])


def shaft():
    s = Rot(0, 90, 0) * Cylinder(P.shaft_dia / 2, P.shaft_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Pos(-(P.shaft_length - P.housing_length) / 2, 0, 0) * s


PARTS = {  # part number: (builder, material)
    "P-001_housing": (housing, "aluminium"),
    "P-002_shaft": (shaft, "steel"),
}


def check_solid(pn, shape):
    n = len(shape.solids())
    if n != 1 or not shape.is_valid:
        raise RuntimeError(f"{pn}: {n} solids, valid={shape.is_valid} - every part must be one valid solid")


def main():
    d_step, d_mesh, d_asm = (os.path.join(ROOT, x) for x in ("05_COMPONENT_CAD", "14_EXPORTS_STL_3MF", "06_ASSEMBLIES"))
    for d in (d_step, d_mesh, d_asm):
        os.makedirs(d, exist_ok=True)
    summary = {}
    for pn, (fn, mat) in PARTS.items():
        s = fn()
        check_solid(pn, s)
        export_step(s, os.path.join(d_step, pn + ".step"))
        export_brep(s, os.path.join(d_step, pn + ".brep"))
        export_stl(s, os.path.join(d_mesh, pn + ".stl"), tolerance=0.05)
        bb = s.bounding_box()
        summary[pn] = dict(material=mat, volume_mm3=round(s.volume, 1), mass_kg=round(s.volume * DENSITY[mat], 4),
                           bbox_mm=[round(v, 3) for v in (bb.min.X, bb.min.Y, bb.min.Z, bb.max.X, bb.max.Y, bb.max.Z)])
        print(pn, summary[pn], flush=True)
    with open(os.path.join(d_asm, "assembly_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(status="valid", parts=summary, total_mass_kg=round(sum(v["mass_kg"] for v in summary.values()), 4)), fh, indent=1)


if __name__ == "__main__":
    main()
