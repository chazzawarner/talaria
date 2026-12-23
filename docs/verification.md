# Verification framework

**Proposed for approval, 2026-12-23.** Steps 1 to 4 exist in part for landing. The rest is not built.

## The question each step answers

| Step | Question | Method | When |
|---|---|---|---|
| 1. Model | Is the physics right? | Closed-form answers, conserved quantities, halved time step, a second simulator given the same commands | Every change |
| 2. Plan | Does the plan obey its own limits? | Recompute every limit between nodes; fly the plan without feedback through separate equations | Every run |
| 3. Answer | Is it the right answer? | A published result, and an implementation we did not write | Every change |
| 4. Flight | Does it work with feedback? | Stated limits on the end of the flight | Every run |
| 5. Spread | How often does it work? | Many seeded runs; success rate with a confidence interval; every failure explained | Before a claim |

A problem is not done until all five have evidence, or the gap is written down.

## Rules

1. **A check must be seen to fail.** Each has a test that breaks the thing it guards.
2. **Status is not evidence.** Not a solver's "solved", nor a simulator that returns without error.
3. **Limits come first,** with a reason, before the result is seen. They are not loosened to pass.
4. **Compare simulators without feedback.** Feedback hides model errors.
5. **Say what was not tested.** Results are pass, fail, blocked or not run.

The first two were earned. Basilisk silently discards the gravity written in a MuJoCo scene, and
our first contact run hovered without an error until a hand calculation caught it. Feedback also hid
a gravity error of ours behind 14 nm of agreement.

## What to build

- `talaria verify [problem]`: runs steps 1 to 4 and writes one evidence table with the commit,
  versions, limits, values and anything not run. Exit code says pass or fail.
- One evidence file per problem, naming its published source, outside implementation, conserved
  quantities and limits. A problem without one cannot be marked done.
- `--break`: applies known faults (no gravity, wrong mass flow, thrust 3% high, a late command, a
  skipped constraint) and requires a check to catch each one.
- A short agent skill, `verify-talaria`, that runs the real command line, keeps the exported zip as
  proof and cleans up after itself.

## Borrowed from pstack

[Create a verification skill](https://github.com/cursor/plugins/blob/main/pstack/skills/create-verification-skill/SKILL.md):
drive the real product and keep the evidence. [Formal verification](https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md):
a check that has never failed proves nothing. [Explain the number](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-explain-the-number/SKILL.md):
ask what else a number could be measuring.

pstack is built around applications and does not cover numerical truth, so steps 1, 3 and 5 are ours.
Formal proof can wait. Its best target here is command timing and expiry during replanning.
