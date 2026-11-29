"""The files each kind of result depends on - typed ONCE.  A result record is stamped with the digest of its list; the
report rejects the record as stale when any of these files changed since.  Used by fe_case.py (stamp), report.py (load),
the interference stage (tools/interference_check.py --stamp-inputs-from {{PACKAGE}}.inputs:GEOMETRY) and
`python src/{{PACKAGE}}/evidence.py check ... --inputs-from {{PACKAGE}}.inputs:FE`.

Paths are relative to the project root.  List what the result really depends on: too little and a stale result passes,
too much and every edit makes everything stale.  Add a module here when a result starts importing it.
"""
PARAMS = ["src/{{PACKAGE}}/params.py"]
GEOMETRY = PARAMS + ["src/{{PACKAGE}}/cache.py", "src/{{PACKAGE}}/cad.py", "src/{{PACKAGE}}/model.py"]
FE = PARAMS + ["src/{{PACKAGE}}/cache.py", "src/{{PACKAGE}}/cad.py", "src/{{PACKAGE}}/fe_case.py", "src/{{PACKAGE}}/fe_guards.py"]
