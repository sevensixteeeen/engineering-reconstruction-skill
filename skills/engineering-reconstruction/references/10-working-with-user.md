# 10 Working with the user

## Explain in plain language

- Lead with the outcome and what it means for the design, then the numbers. "The pin groove is safe with a factor of
  3.0 (target 1.5); the main fillet is the weak point at 2.3." Then the detail for those who want it.
- Define a term the first time (fatigue factor, simply supported, mesh convergence) in half a sentence.
- Say what is verified and what is not, in the same message. Never round a PARTIAL up to "done".

## Present options with numbers, recommend, ask

When a decision is material - geometry that changes other parts, a boundary-condition choice, an acceptance criterion,
the official value of a convergence study, a long run, a push, anything hard to undo:

1. State the problem and why it matters.
2. Give the options as a short table: what changes, the key numbers for each (margin, mass, cost in hours), the knock-on
   checks each needs.
3. Recommend one and say why.
4. Ask, and wait. Record the answer in DECISIONS.md with the date and the user's words where they matter.

Do not ask about things with a conventional default; decide them, say so, and move on.

## Work in reviewable steps

- Verify read-only first, then change. For risky steps show the rollback (the commit / tag to return to) before doing it,
  and get an explicit OK per step.
- Time-box studies that may not converge ("one day, scratchpad only") and report the result even if it is "not feasible".
- After each step update PROGRESS.md; the user should be able to stop at any point and resume later.

## When the user cannot be asked

Unattended or headless work (a scheduled run, a test, a session the user left running) does not move a decision to you.
Take the conservative option, record it as "provisional - EST, pending the user's decision (D-xxx open)" with the
alternatives and their numbers, mark criteria and results that depend on it as provisional in the report, and put these
items first in the hand-over. Do not push, publish, delete, rewrite history or start a multi-hour job.

## Long runs and pushes are the user's call

- Before a long run: the command, expected duration and RAM, what to close, what to check afterwards, what to send back.
- Before a push: the dry-run summary, then ask. Before a force-push or a history rewrite: ask again, explicitly.

## Case studies (worked example: the W16 reconstruction)

- **Options with numbers.** An interference fix was presented as options (a) undercut fillet: fillet-zone stress +27 %,
  fatigue factor 6.0 -> 4.7; (b) narrower bearing shell: specific load +11 %, oil film 0.76 -> 0.66 um. The user chose (a);
  later, for the main fillet, (b) R2.5 / 12.2 mm shells (combined factor 1.73) over (c) R1.6 (1.42), by their own rule
  "below 1.5 -> option (b)".
- **The user's criteria, recorded.** The 5 % convergence criterion, the zero-size extrapolation as the official value,
  "fix first, then re-run" after the support error, "R2.5 stays (better margin either way)" - each is quoted and dated in
  the decision log.
- **A time-boxed study.** A duct routing problem got one day of study in a scratch folder (2,700 routing combinations),
  ended "not feasible within the concept scope", and became a documented open item - an honest outcome, reached quickly.
- **Runs in the user's terminal.** Every multi-hour run was handed over as a command with duration, RAM and the checks to
  make afterwards, and the user reported back.
