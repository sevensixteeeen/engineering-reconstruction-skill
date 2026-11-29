"""FE cases (gmsh + scikit-fem, linear elastic) with load-model guards.  Each case returns a record with inputs, mesh,
boundary conditions (as text - they are decisions), guards, results, hand checks, artefact labels, assumptions and
limitations; fe_guards.run_cases writes it, or <case>_FAILED.json if any guard or step fails (exit code 1).

    python -m {{PACKAGE}}.fe_case [case ...]          # example case: shaft_axial

The example case (the template shaft, clamped at one end, axial pressure on the other) runs in seconds; copy its pattern:
select faces from the CAD / parameters (never by a hard-coded number that a parameter can reach), check the selected area
and the ASSEMBLED load before the solve, check equilibrium and support reactions after it, compare with a hand
calculation where one exists, and label peaks that sit on modelling singularities.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile

import numpy as np

from . import cad
from . import fe_guards as G
from .evidence import stamp
from .params import MATERIALS, P, ROOT

OUT = os.path.join(ROOT, "08_SIMULATIONS", "fea")
from .inputs import FE as INPUTS                  # the files this result depends on - listed once, in inputs.py


def mesh_solid(shape, name, h_max, h_min, refine=()):
    """Tetrahedral mesh of one build123d solid.  refine: [((x, y, z), radius, size)] local refinement balls.  Both size
    limits are set (gmsh clamps local requests to [h_min, h_max]); zero-volume slivers are dropped and counted."""
    import gmsh
    from build123d import export_step
    from skfem import MeshTet
    path = os.path.join(tempfile.gettempdir(), f"fe_{name}_{os.getpid()}.step")
    export_step(shape, path)
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(name)
        gmsh.model.occ.importShapes(path)
        gmsh.model.occ.synchronize()
        sizes = G.gmsh_set_sizes(gmsh, h_max, min([h_min] + [s for _, _, s in refine]))
        if refine:
            fields = []
            for (x, y, z), radius, size in refine:
                f = gmsh.model.mesh.field.add("Ball")
                for k, v in (("XCenter", x), ("YCenter", y), ("ZCenter", z), ("Radius", radius), ("VIn", size), ("VOut", h_max), ("Thickness", radius)):
                    gmsh.model.mesh.field.setNumber(f, k, v)
                fields.append(f)
            fm = gmsh.model.mesh.field.add("Min")
            gmsh.model.mesh.field.setNumbers(fm, "FieldsList", fields)
            gmsh.model.mesh.field.setAsBackgroundMesh(fm)
        gmsh.model.mesh.generate(3)
        tags, coords, _ = gmsh.model.mesh.getNodes()
        etags, enodes = gmsh.model.mesh.getElementsByType(4)
        gamma = np.asarray(gmsh.model.mesh.getElementQualities(list(etags), "gamma"))
    finally:
        gmsh.finalize()
        try:
            os.remove(path)
        except OSError:
            pass
    keep, quality = G.mesh_quality(gamma)
    idx = np.zeros(int(tags.max()) + 1, dtype=np.int64)
    idx[tags.astype(np.int64)] = np.arange(len(tags))
    p = coords.reshape(-1, 3).T.copy()
    t = idx[np.asarray(enodes, dtype=np.int64).reshape(-1, 4)[keep]].T.copy()
    used = np.unique(t)
    remap = -np.ones(p.shape[1], dtype=np.int64)
    remap[used] = np.arange(len(used))
    p, t = p[:, used], remap[t]
    vol = np.einsum("ij,ij->j", np.cross(p[:, t[1]] - p[:, t[0]], p[:, t[2]] - p[:, t[0]], axis=0), p[:, t[3]] - p[:, t[0]])
    neg = vol < 0
    t[0, neg], t[1, neg] = t[1, neg].copy(), t[0, neg].copy()
    stats = dict(nodes=int(p.shape[1]), tets=int(t.shape[1]), sizes=sizes, quality=quality,
                 mean_edge_mm=G.mean_edge_length(p, t), volume_check=G.check_mesh_volume(float(np.abs(vol).sum() / 6), float(shape.volume)))
    return MeshTet(np.ascontiguousarray(p), np.ascontiguousarray(t)), stats


def von_mises(ib, u, lam, mu):
    """Element-mean von Mises stress (MPa) of a vector P1 / P2 solution."""
    from skfem.helpers import sym_grad
    eps = np.asarray(sym_grad(ib.interpolate(u)))
    tr = eps[0, 0] + eps[1, 1] + eps[2, 2]
    s = 2 * mu * eps
    for i in range(3):
        s[i, i] = s[i, i] + lam * tr
    vm = np.sqrt(0.5 * ((s[0, 0] - s[1, 1]) ** 2 + (s[1, 1] - s[2, 2]) ** 2 + (s[2, 2] - s[0, 0]) ** 2)
                 + 3 * (s[0, 1] ** 2 + s[1, 2] ** 2 + s[0, 2] ** 2))
    return vm.mean(axis=1)


def resultant(ib, vec, order=2):
    """Force resultant of a load (or reaction) vector: the sum over every dof of each component."""
    return np.array([vec[ib.nodal_dofs[i]].sum() + (vec[ib.edge_dofs[i]].sum() if order == 2 else 0.0) for i in range(3)])


def solve_system(K, f, D, solver="direct"):
    """Direct sparse solve, or PCG with a diagonal preconditioner.  Memory, measured on P2 tetrahedra on a laptop: direct
    3.5 GB at 21k tets / 109k dof, PCG ~1 GB at 10k tets - size the mesh and the solver to the free RAM (07-heavy-jobs)."""
    from skfem import condense, solve
    Kc, fc, xc, Ic = condense(K, f, D=D)
    if solver == "pcg":
        from skfem.utils import build_pc_diag, solver_iter_pcg
        return solve(Kc, fc, xc, Ic, solver=solver_iter_pcg(M=build_pc_diag(Kc), rtol=1e-10, maxiter=20000))
    return solve(Kc, fc, xc, Ic)


def case_shaft_axial(h_max=6.0, h_min=1.0, solver="direct"):
    from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, LinearForm, asm
    from skfem.models.elasticity import lame_parameters, linear_elasticity
    mt = MATERIALS["steel_42CrMo4_QT"]
    shape = cad.shaft()
    m, mesh = mesh_solid(shape, "shaft", h_max, h_min)
    bb = shape.bounding_box()
    x0, x1 = bb.min.X, bb.max.X
    sel_tol = 1e-3                                   # mm: on-face tolerance, far below any feature of the part
    fixed = m.facets_satisfying(lambda x: x[0] < x0 + sel_tol, boundaries_only=True)
    loaded = m.facets_satisfying(lambda x: x[0] > x1 - sel_tol, boundaries_only=True)

    e = ElementVector(ElementTetP2())
    ib = Basis(m, e, intorder=4)
    lam, mu = lame_parameters(mt["E"], mt["nu"])
    fb = FacetBasis(m, e, facets=loaded, intorder=4)
    a_end = math.pi * P.shaft_dia ** 2 / 4
    a_mesh = float(fb.dx.sum())
    # the faceted face is smaller than the true circle (-2 % at h 6 mm): a missing face would be far more
    guards = dict(loaded_area=G.check_area(a_mesh, a_end, rel_tol=0.03, ref_note="end face = pi d^2 / 4 from params"))
    p = P.design_load_n / a_mesh                      # scale to the MESHED area, so the applied force is exactly the design load

    @LinearForm
    def pressure(v, w):                              # acts against the outward normal (compression of the end face)
        return -p * (w.n[0] * v.value[0] + w.n[1] * v.value[1] + w.n[2] * v.value[2])
    f = asm(pressure, fb)
    applied = resultant(ib, f)
    guards["assembled_load"] = G.check_force(applied, [-P.design_load_n, 0.0, 0.0], rel_tol=0.01, side_tol=0.001)

    K = asm(linear_elasticity(lam, mu), ib)
    D = ib.get_dofs(fixed).all()
    u = solve_system(K, f, D, solver)
    reaction = resultant(ib, K @ u - f)               # non-zero only at the fixed dofs
    guards["equilibrium"] = G.check_force(-reaction, applied, rel_tol=1e-6, side_tol=1e-6, label="support reaction vs applied load")

    vm = von_mises(ib, u, lam, mu)
    cent = m.p[:, m.t].mean(axis=1)
    i_pk = int(np.argmax(vm))
    mid = np.abs(cent[0] - (x0 + x1) / 2) < max(5.0, h_max)
    nominal = P.design_load_n / a_end
    guards["hand_stress"] = G.check_hand_calc(float(vm[mid].mean()), nominal, rel_tol=0.03, label="mid-length stress vs F / A")
    d_end = float(-u[ib.nodal_dofs[0]][np.isin(np.arange(m.p.shape[1]), m.facets[:, loaded].ravel())].mean())
    d_hand = P.design_load_n * (x1 - x0) / (mt["E"] * a_end)
    guards["hand_shortening"] = G.check_hand_calc(d_end, d_hand, rel_tol=0.05, label="end shortening vs F L / (E A)")
    labels = G.flag_peak(cent[:, i_pk], [("the fully fixed end face (clamp restrains the Poisson contraction)",
                                          [x0, cent[1, i_pk], cent[2, i_pk]], 2 * h_max)])
    rec = dict(
        method=f"linear elastic FE, gmsh tetrahedra, scikit-fem P2, {solver} solve",
        inputs=dict(design_load_n=(P.design_load_n, "EST"), shaft_dia=(P.shaft_dia, "CALC"), material=dict(mt)),
        mesh=mesh,
        boundary_conditions="end face x_min fully fixed (all components); uniform pressure F / A on end face x_max. "
                            "Decision: D-00x (replace) - a full clamp is stiffer than any real support; a peak at that face is a BC artefact "
                            "(labelled under artefacts when it occurs).",
        guards=guards,
        results=dict(peak_MPa=float(vm[i_pk]), peak_xyz=cent[:, i_pk].tolist(), p999_MPa=float(np.quantile(vm, 0.999)),
                     nominal_MPa=nominal, mid_mean_MPa=float(vm[mid].mean()), end_shortening_mm=d_end,
                     yield_factor_nominal=mt["yield_"] / nominal, dofs=int(ib.N)),
        artefacts=labels,
        assumptions=["linear elastic, small strain", "static load, no dynamics", "material data: " + mt["source"]],
        limitations=["peak values at the clamped face are not material stresses (see artefacts)", "no mesh convergence study for this example case"],
    )
    return stamp(rec, ROOT, INPUTS)


CASES = dict(shaft_axial=case_shaft_axial)

if __name__ == "__main__":
    G.run_cases(CASES, OUT, names=sys.argv[1:] or None)
