# 11. What Basilisk does, and what Talaria does

**Proposed, 2026-12-24.** Replaces the rule "physics belongs to Basilisk", which grew out of
[ADR 10](0010-library-first.md) and says too little. The rest of ADR 10 stands.

## Decision

**Basilisk moves things. Talaria says what they are, what they are told to do, and whether it went well.**

| Basilisk, with MuJoCo inside it | Talaria |
|---|---|
| State and time: every integration of the simulated motion | The problem: scenario, limits, outcome |
| Rigid bodies, joints, springs, latches, contact | The craft: shape, masses, engines, coefficients, where they come from |
| Gravity, orbits, falling mass | Guidance, navigation and control |
| Any other force it has a model of that fits | Forces it has no fitting model of, under the rules below |
| | Checks, independent second calculations, records, pictures |

**A model of our own** is allowed when Basilisk has no model that fits. It must:

1. Be a Basilisk model in `packages/basilisk/cpp/`, which Basilisk calls at every stage of every step.
   It returns a push and a turn, or sets a mass or where a joint's stops are. It never sets a position or a speed.
2. Leave `vendor/` as it is.
3. Say in the [decision log](../decision-log.md) which Basilisk model was looked at, and why it does not fit.
4. State the range it holds in, and be compared with something published.
5. Be worked out a second time, separately, by a check in every run.

**Repairs to MuJoCo's own data** are allowed where Basilisk leaves it wrong, if they add no physics and a test shows
both the fault and the repair.

**Never ours:** a second integrator that flies a scenario, a rigid-body or contact solver, a patched Basilisk.
Integrating the equations to *check* a plan or a flight is not flying it, and is encouraged.

## Where today's code stands

| | |
|---|---|
| Air on Starship, `cpp/air.h` | Ours, by the rules. Basilisk's drag is a ball or flat facets in thin air, with no lift from a long hull |
| Liquid in tanks and pipes, `cpp/plumbing.h` | Ours, by the rules. The pipe returns a push; the tank sets its joint's stops. Basilisk's tanks attach only to its single-hub spacecraft. The liquid's fall has only a loose published comparison so far, so rule 4 is not fully met |
| Latches regripped after a mass changes, `Grips` | A repair |
| Pushes from thrusters and engines | Worked out by the lab, held for one control period, moved by Basilisk |
| How fast throttles, swivels and flaps follow orders | **Not yet settled.** The lab steps these in Python. They are simple limits on rate, but they are states, so by this rule they belong in Basilisk. Move them when one needs to react within a control period |
| `analytic` backend | Flies landings without Basilisk. An exception, kept only as a cross-check and to replay old records |

## Why

The short rule was read two ways. Strictly, Starship could not fall through air, as Basilisk has no
air that fits it. Loosely, anything could be added. What matters is that one program owns the motion, so that two
never disagree about where a craft is, and that a force we wrote is not trusted just because
Basilisk carried it.

## Costs

- Rule 5 means writing each force twice.
- A force in C++ needs a build and a shim. Python would be quicker to write, but would hold the force still within a step.
