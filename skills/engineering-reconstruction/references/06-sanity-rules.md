# 06 Sanity rules: production parts, circular validation, material data

## 1. If a check fails a known-working production part, the check is wrong

A real product that runs for years is evidence. When a method says it fails - in a region and at a condition where
production designs demonstrably work - first suspect the method: the material data, the load, the temperature, the
boundary conditions, the criterion. Test the method on the production-range case (a known-good input) before you
believe it on yours. If it fails there too, it cannot separate good from bad: the honest status is
**NOT ASSESSABLE with the available data**, plus what data would decide it. Do not report "FAILS" and do not quietly
drop the check.

## 2. Flag circular validation

A model that was tuned to hit a target cannot afterwards be validated by hitting it. Typical forms:

- a multiplier / calibration factor chosen because it reproduces the published power, heat share or temperature;
- a geometry factor recalibrated so that a derived quantity (compression ratio, displacement, balance) comes out exactly
  on target;
- an estimate chosen "because it is the only value that keeps X at the limit".

This is allowed - it is often the only way with public data - but say it: "calibrated to the published X, so agreement
with X is not a validation". Keep the uncertainty band (e.g. multiplier 1.0-2.0), report the sensitivity of the key
results to it, and look for an independent check (a different published quantity the calibration did not use).

## 3. Check material data assumptions

- **Temperature.** Strength at room temperature is not strength at 250-400 degC (aluminium alloys lose most of it). Use
  hot data, and say which: short-exposure vs long-exposure (overaged) data differ greatly.
- **Fatigue data at temperature** are rarely public; scaling fatigue with tensile strength is an estimate - tag it EST.
- **Surface treatments, size effects, mean stress**: state whether credited (nitriding, rolling, shot peening) and which
  mean-stress rule; report sensitivities rather than picking the favourable one.
- Cite the source of every material value (handbook, data sheet) in the material table.

## 4. Other quick sanity checks

- Units: one system throughout (mm, N, MPa, K); check one hand value per case.
- Orders of magnitude against published ranges (heat into a piston as % of fuel energy, bearing specific loads, film
  thickness, gas temperatures).
- Energy and force balances close.
- A result that changed a lot after a small change: find out why before reporting it.
- Comments and docstrings are claims - verify them like results.

## Case studies (worked example: the W16 reconstruction)

- **Hot fatigue that failed production pistons.** With alloy data after 10,000 h at temperature (the overaged lower
  bound) and fatigue scaled with tensile strength, the piston "failed" hot fatigue by factors of 3-10 (0.10-0.28). The
  heat-input study then showed that at the lowest heat multiplier - crown 272 degC, inside the 270-310 degC range of
  production pistons - the factors were still 0.23-0.51. Production pistons run there, so the method cannot separate good
  from bad. The status was reframed (D-045) from "FAILS" to "hot fatigue NOT ASSESSABLE with available public data; crown
  376 degC above the typical range - OPEN: cooling upgrade and hot-strength alloy with manufacturer data". All numbers
  were kept.
- **A room-temperature factor that meant nothing.** The piston FE record carried a fatigue factor of 2.05 against the
  room-temperature fatigue limit for a 380 degC crown. The report now says explicitly that it is not an acceptance measure.
- **A multiplier kept because it hits the targets.** The heat-transfer multiplier 2.0 was kept because it is the only
  value near the published piston heat share and the only one that keeps the exhaust temperature at the published 980 degC
  limit. That is calibration to targets, recorded as such with the 1.0-2.0 band and the results at 1.0 / 1.5 / 2.0.
- **A recalibrated factor presented as a check.** The compression ratio measured on the CAD (9.0007) came from a chamber
  factor recalibrated after each geometry change to give 9.0. It shows the CAD is consistent with the factor, not that
  the chamber is right.
- **A first report corrected.** The first summary of the heat study said the piston heat share was 3.1 %; the record said
  2.8 % (3.1 % was another case). Corrected in the decision log the same day - read numbers from records, not from memory.
