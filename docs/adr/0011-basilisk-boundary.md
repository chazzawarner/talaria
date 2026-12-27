# 11. What Basilisk does, and what Talaria does

**Accepted, 2026-12-24.** Replaces the rule "physics belongs to Basilisk", which grew out of
[ADR 10](0010-library-first.md) and says too little. The rest of ADR 10 stands. Redrafted the same day: the first
draft gave all guidance, navigation and control to Talaria, as if Basilisk had none.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../images/architecture-dark.svg">
  <img src="../images/architecture-light.svg" alt="Talaria describes the scenario and craft. Its flight software sends commands to the spacecraft simulation, where Basilisk and MuJoCo move everything, and only navigation brings the true state back. Talaria checks and records both. Basilisk's own flight software is there but not used">
</picture>

## Decision

Basilisk is both a spacecraft simulation and flight software, so there are two boundaries, not one.

| | Basilisk | Talaria |
|---|---|---|
| **Spacecraft simulation** | Everything that moves: state and time, rigid bodies, joints, latches, contact, gravity, falling mass, and any other force it has a fitting model of | What the craft is: shape, masses, engines, coefficients, and their sources. Forces Basilisk has no fitting model of |
| **Flight software** | Standard parts, where one fits: attitude control, thruster allocation, pulse timing, filters | The guidance being studied, mission logic, and control that Basilisk lacks |
| **Around both** | | Scenarios, limits, checks, second calculations, records, export, the app |

**Never ours:** a second integrator that flies a scenario, a rigid-body or contact solver, a patched Basilisk.
Integrating the equations to *check* a plan or a flight is not flying it, and is encouraged.

### Spacecraft simulation: a force of our own

Allowed when Basilisk has no model that fits. It must:

1. Be a Basilisk model in `packages/basilisk/`, which Basilisk calls at every stage of every step.
   It returns a push and a turn, or sets a mass or where a joint's stops are. It never sets a position or a speed.
2. Leave `vendor/` as it is.
3. Say in the [decision log](../decision-log.md) which Basilisk model was looked at, and why it does not fit.
4. State the range it holds in, and be compared with something published.
5. Be worked out a second time, separately, by a check in every run.

**Repairs to MuJoCo's own data** are allowed where Basilisk leaves it wrong, if they add no physics and a test shows
both the fault and the repair.

### Flight software: a controller of our own

1. Guidance is Talaria's purpose, and needs no excuse. It passes `verification.py` and an independent oracle.
2. Before writing a standard part, such as attitude control or thruster allocation, look at Basilisk's. Use it, or say in the
   decision log why it does not fit.
3. It learns the true state only through navigation, whoever wrote it.
4. **It runs outside Basilisk,** in Talaria's own flight loop, and hands over commands. Guidance can then be tested, or
   used elsewhere, without a simulator.

**We do without Basilisk's scheduling and messages.** They let many modules run at different rates and pass each other data.
Our loop reads the state, decides and commands once per control period. Look again when we need
sensors at several rates, computing delays, real hardware in the loop, or many Basilisk modules at once.

## Rust

Basilisk has taken modules written in Rust since July 2026, and the version we vendor has this.
[Its guide](https://github.com/AVSLab/basilisk/blob/develop/docs/source/Learn/makingModules/rustModules.rst) calls it experimental, and
says that it may change between releases.

It is for writing a module that goes *into* Basilisk. It does not offer a way to run Basilisk *from* Rust, which is what
[ADR 9](0009-rust-host-basilisk-worker.md) found missing and our C shim does. Its build also expects Basilisk's whole Python
build, which we leave out.

So nothing moves now. A new force or controller could be written in Rust once the interface settles.
That would still be a Basilisk module, not an integrator of our own.

## Where today's code stands

| Spacecraft simulation | |
|---|---|
| Air on Starship, `cpp/air.h` | Ours, by the rules. Basilisk's drag is a ball or flat facets in thin air, with no lift from a long hull |
| Liquid in tanks and pipes, `cpp/plumbing.h` | Ours, by the rules. The pipe returns a push; the tank sets its joint's stops. Basilisk's tanks attach only to its single-hub spacecraft. The liquid's fall has only a loose published comparison so far, so rule 4 is not fully met |
| Ropes, `cpp/ropes.h` | Ours, by the rules. Basilisk has no rope. MuJoCo's gives the length and direction; its own pull would also push a slack rope and drag on one being paid out |
| Latches regripped after a mass changes, `Grips` | A repair |
| Pushes from thrusters and engines | Worked out by the lab, held for one control period, moved by Basilisk |
| How fast throttles, swivels and flaps follow orders | Limits on rate, stepped by the lab in Python. They are states, so by this rule they belong in Basilisk. They stay while stepping them more often changes nothing that matters, as [measured](../test-results.md#how-often-engines-and-flaps-are-stepped). Move them when one has to react within a control period |
| `analytic` backend | Flies landings without Basilisk. An exception, kept only as a cross-check and to replay old records |

| Flight software | |
|---|---|
| Guidance: G-FOLD, SCvx, HCW, D'Souza, Starship's flip, the approach to a port | Ours, by rule 1 |
| Attitude control, written separately for docking, the Moon and Starship | Ours. `mrpFeedback` and `mrpPD` have one gain for all three axes, and Starship is not caught with it: [measured](../test-results.md#our-controllers-against-basilisks) |
| Thruster allocation and pulses, `thrusters.py`, `lunar_flight.py` and `crane_flight.py` | Ours. `forceTorqueThrForceMapping` burns 1.6 to 2.8 times the propellant, and gives wrong answers for engines that all point one way. `thrFiringRemainder` works, and gains nothing: [measured](../test-results.md#our-controllers-against-basilisks) |
| Navigation | Perfect, and ours. Look at Basilisk's sensor models and filters first when it stops being perfect |

The four Basilisk modules named are plain C, and were compiled unmodified. They do not link as the simulation does: each includes message code that
Basilisk's Python build generates, so we would have to write or generate that as well.

## Why

The short rule was read two ways. Strictly, Starship could not fall through air, as Basilisk has no
air that fits it. Loosely, anything could be added. What matters is that one program owns the motion, so that two
never disagree about where a craft is, and that a force we wrote is not trusted just because
Basilisk carried it.

Flight software differs. Two controllers can disagree without either being wrong, so there is no
need for one owner. There is still no sense in rewriting a tested controller, and one we do write has something to be compared with.

## Costs

- Working each force out a second time means writing it twice.
- A force in C++ needs a build and a shim. Python would be quicker to write, but would hold the force still within a step.
- Each Basilisk controller we use needs shim code, and ties that flight software to Basilisk.

## Alternatives

- *Run our flight software as Basilisk modules.* Closer to how Basilisk is meant to be used. Ours is Python, so it means
  Basilisk's Python build, 254 MB installed, or a rewrite. It gains the scheduling we do not need yet.
