"""Interference model for tools/interference_check.py.

    python tools/interference_check.py {{PACKAGE}}.model --static --kinematic --out 06_ASSEMBLIES/interference_report.json

parts(state) returns every positioned instance for one state.  STATES must cover: a coarse sweep of the whole cycle, FINE
steps around every event where parts come close (TDC, valve opening, end stops, mesh entry), and every EXTREME setting of
anything adjustable (phaser limits, tolerance stack-ups, actuator end positions) - a check at the mid setting proves
nothing about the limits.
"""
from __future__ import annotations

from build123d import Pos, Rot

from . import cad
from .params import P

STATIC_STATE = {"angle": 0.0, "shift": 0.0}


def sweep(period=360.0, coarse=30.0, fine=(), settings=({},)):
    """Coarse angles over the period + fine windows [(centre, half_width, step)], combined with every settings dict
    (e.g. [{'phaser': -26}, {'phaser': 0}, {'phaser': 26}]).  period: 720 deg for a four-stroke engine (cam and valve
    events repeat every two turns), 360 deg for crank-only or two-stroke motion (the example shaft)."""
    angles = {round(k * coarse, 6) for k in range(int(round(period / coarse)))}
    for c, hw, st in fine:
        n = int(round(2 * hw / st))
        angles |= {round((c - hw + i * st) % period, 6) for i in range(n + 1)}
    return [dict(s, angle=a) for s in settings for a in sorted(angles)]


# the example shaft can slide axially by its end float: check both end positions, not only the middle
STATES = sweep(coarse=90.0, fine=[(0.0, 10.0, 5.0)], settings=[{"shift": -0.5}, {"shift": 0.0}, {"shift": 0.5}])
MOVING = r"^P-002_shaft"
EXPECTED = [
    # (regex a, regex b, why it is intended[, max overlap mm3 - measured; larger is a clash])
]
WATCH = [
    # (regex a, regex b, minimum clearance mm, label)
    (r"^P-002_shaft", r"^P-001_housing", 0.02, "shaft to bore: radial clearance >= 0.02 mm"),
]


def parts(state):
    s = cad.shaft()
    s = Pos(state.get("shift", 0.0), 0, 0) * (Rot(state.get("angle", 0.0), 0, 0) * s)
    return [("P-001_housing", cad.housing()), ("P-002_shaft", s)]
