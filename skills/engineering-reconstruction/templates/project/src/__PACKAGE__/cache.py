"""BREP cache for expensive solids.  The key includes a hash of the generating source files, so stale geometry is never
reused: change params.py (or any listed module) and every cached solid is rebuilt on the next call.

    from .cache import cached
    housing = cached("housing", build_housing, files=["cad.py"])
"""
from __future__ import annotations

import hashlib
import os
import re

from .params import ROOT

CACHE = os.path.join(ROOT, ".cache")
_SRC = os.path.dirname(os.path.abspath(__file__))
_BASE = ["params.py"]            # every cached solid depends on these (add layout / skeleton modules here)


def _digest(files):
    h = hashlib.sha1()
    for f in _BASE + list(files):
        with open(os.path.join(_SRC, f), "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def cached(name, builder, files=()):
    """builder() or its cached BREP.  files: module files (relative to this package) the shape depends on."""
    from build123d import export_brep, import_brep
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{name}_{_digest(files)}.brep")
    if os.path.exists(path):
        return import_brep(path)
    shape = builder()
    if not shape.is_valid:
        raise RuntimeError(f"{name}: builder returned an invalid solid - not cached")
    export_brep(shape, path)
    old = re.compile(re.escape(name) + r"_[0-9a-f]{12}\.brep$")      # exactly this name: 'piston' must not delete 'piston_pin_*'
    for f in os.listdir(CACHE):                                      # drop older versions of this solid
        if old.match(f) and os.path.join(CACHE, f) != path:
            os.remove(os.path.join(CACHE, f))
    return shape
