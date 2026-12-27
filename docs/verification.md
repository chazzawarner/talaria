# Verification

## Now: testing the code we write

In force since 2026-12-23, for every change:

- **Types and lint:** strict `mypy` and `ruff`, clean.
- **Tests by example:** each module against answers worked out by hand or by others.
- **Tests by rule:** generated inputs, for what must always hold. Splitting a time step changes
  nothing; a command flies exactly while valid; thrust stays within the engine.
- **A bug fix starts with a test that fails.**
- **New checks and safety rules are tried against a planted bug.** Coverage shows that code ran, not
  that a test would notice it being wrong.

That is what every change must meet.

## Now: gathering evidence on any run

`talaria verify` takes any scenario or recorded run and answers four questions. It says "not run", with the reason, for
whatever does not apply.

| Question | How | Applies to |
|---|---|---|
| Does every limit hold, in the plan and the flight? | Our own checks | Every problem |
| With this scenario's timing, can any order of late, bad or lost answers make it fly the wrong plan? | TLA+ | Any that plans again in flight |
| Did this run do only what that model allows? | TLA+ | The same |
| Is the plan safe at **every instant**, not just where we looked? | Lean, in exact fractions | Descents with steady thrust between points |

Beside it, `talaria campaign` says how often a scenario works. And when guidance says "infeasible", it can hand over a proof
that any answer would contradict itself, which each run checks by plain arithmetic. [formal/](../formal/README.md) says what
these tools do and do not show.

## Now: accepting a plugin

`talaria verify --plugin NAME` examines installed guidance before anyone relies on it, and `--self` shows that the examination works, by
giving it 23 plugins with one planted fault each and two with none. Together they take seconds.

```sh
uv run talaria verify --self
uv run --with-editable examples/least_effort talaria verify --plugin least_effort --config '{segments: 60}'
```

The plugin runs alone, in two processes one after the other, on a few made-up problems. Nothing is flown.

| Question | Fails if |
|---|---|
| Loads and fits the interface | It cannot be imported or made, or has no `solve` |
| Keeps apart from the lab and simulators | Either is in memory by its last answer, however late it was imported |
| Refuses a setting it does not know | A misspelt one is ignored |
| Answers every problem | It raises, hangs for a minute, ends the process or returns something else |
| Leaves the problem as it was | Any number in it changed |
| Plans keep every limit and arrive | One of the checks made on every run fails |
| Plans start and end where asked | Start, mass, epoch, duration or gravity is not the problem's |
| Says so when it has no plan | It says "infeasible" of a problem with an answer, or gives no reason. Claiming to have solved the impossible is a warning, since Talaria refuses the plan |
| Proof that there is no plan | It offers one, and the arithmetic does not hold |
| Same answer when asked again, and in another process | One bit differs |
| New plans in flight | `update` raises, or offers a plan that Talaria refuses |

An answer is `pass`, `warn`, `fail`, `not run` where it does not apply, or `blocked` where it does and could not be looked into. The
verdict is **rejected** if anything failed, **unverified** if anything was blocked, and otherwise **accepted**. Only the last exits with 0.
`runs/acceptance-NAME/acceptance.json` holds it all, with hashes of the plugin's files, of its answers and of the lab that judged
them. It has no dates or timings, so asking again on the same machine gives the same file.

**Accepted does not mean right.** Whether the answer is the best one is always "not run": see step 3 of [B](#b-each-problem). The plugin is
trusted code, as [ADR 7](adr/0007-entry-points.md) says. This catches mistakes, not malice.

## The full framework

Some of this is built and some is direction. [What is left](#what-is-left) lists the rest.

Two separate questions, with separate evidence:

- **A. Is Talaria honest?** Given any scenario, guidance or physics, including bad ones, does it run
  them as specified and report what happened? Asked when Talaria changes.
- **B. Is this problem solved?** Is the physics right, and is the answer right? Asked for each problem.

Neither implies the other. A correct algorithm in a dishonest framework gives results nobody should
trust, and an honest framework will faithfully report a bad algorithm.

An example of A failing: ADR 5 says a plan that fails its checks is not flown. Every problem passed
its checks, so nobody noticed that Talaria flew such plans anyway. Guidance written to lie exposed it.

### A. Talaria itself

| Where | Must always hold | Method |
|---|---|---|
| Scenario to problem | The problem posed is the one written: units, frame, reserve, target | Types, and tests over generated scenarios |
| Problem to guidance | Guidance cannot see the vehicle file or true physics | Import tests; change only the plant and require an identical plan |
| Guidance to flight | Only a plan that passed every check is flown | Lying guidance, late guidance, crashing guidance, on the ground and in flight |
| Command to physics | No command is applied outside its valid time | Tests, and **TLA+** for replanning |
| Physics to checks | A silent fault is caught | Known faults: no gravity, wrong mass flow, thrust 3% high |
| Whole run | Ends in exactly one outcome; "pass" only if every check ran and passed | Tests above; **TLA+** could cover it |
| Record | Holds what was flown; replay agrees; tampering shows | Replay and tamper tests |

Any new guidance or physics plugin must pass one shared set of tests before it is accepted. For guidance that is
[`talaria verify --plugin`](#now-accepting-a-plugin).

### B. Each problem

| Step | Question | Method | When |
|---|---|---|---|
| 1. Model | Is the physics right? | Closed-form answers, conserved quantities, halved time step, a second simulator given the same commands | Every change |
| 2. Plan | Does the plan obey its limits? | Recompute every limit between nodes; fly the plan without feedback through separate equations | Every run |
| 3. Answer | Is it the right answer? | A published result, and an implementation we did not write. **Lean** for the mathematics behind it | Every change |
| 4. Flight | Does it work with feedback? | Stated limits on the end of the flight | Every run |
| 5. Spread | How often does it work? | Many seeded runs; a confidence interval; every failure explained | Before a claim |

### Formal methods

| Tool | Proves | Cannot tell us |
|---|---|---|
| **TLA+** | That no ordering of events, within stated bounds, breaks a rule | Anything about numbers or physics, or that the code matches the model |
| **Lean** | That a mathematical statement is true | That our code implements it, that rounding is harmless, or that the model fits reality |

**TLA+ is mostly for A.** While the flight loop did one thing at a time, tests covered its orderings. Replanning ended
that: guidance may offer a plan that has already begun, one that starts after the present one ends, or a bad one while a good one
waits. The [model](../formal/tla/Replanning.tla) assumes nothing about guidance: any plan may come at any time. It checks that every
command comes from a checked plan that is in force, that each plan starts on time, and that there is never a gap.

It returns in B where a vehicle has modes: touchdown (when may the engine be cut?) and docking
(approach, hold, abort, latch). Mars Polar Lander was most probably lost to exactly this kind of
fault: a false touchdown signal, remembered from leg deployment, shut its engines down in the air
([JPL board, 2000](https://www.cs.washington.edu/homes/leveson/accidents/mpl_report_1.pdf)).

**Lean is only for B.** Four claims in [our mathematics](math/pdg.md) carry weight in every run:

1. The tangent bound is safe: a plan satisfying it satisfies the true thrust limit.
2. The chord bound is generous: if that problem is infeasible, so is the original transcription.
3. The glide slope holds between nodes if the three control points satisfy it.
4. Checking thrust at one end of an interval covers the whole interval.

All four are [proved](../formal/proofs/TalariaProofs), and a checker built on the last two reads real plans. Proving that the relaxation itself is lossless is a
research project. We measure its gap on every run instead.

**Cheaper than either: check the solver's certificates.** With "infeasible" Clarabel returns numbers that prove it. We
check them ourselves, exponential cones included, in every run that gets that answer. Those for "optimal" are not checked.

Neither tool replaces the numerical steps. No proof would have caught Basilisk discarding gravity.

### Rules

1. **A check must be seen to fail.** Each has a test that breaks the thing it guards.
2. **Status is not evidence.** Not a solver's "solved", nor a simulator that returns without error.
3. **Limits come first,** with a reason, before the result is seen. They are not loosened to pass.
4. **Compare simulators without feedback.** Feedback hides model errors.
5. **Say what was not tested.** Results are pass, fail, blocked or not run.
6. **A model or proof names the code it describes,** and is revisited when that code changes.

### What is left

1. The rest of A in `talaria verify --self`. It covers guidance plugins. Known faults in physics, in the record and in replay are
   still only in the tests, and a `SimulationBackend` of your own cannot be examined yet.
2. Steps 1 and 3 of B in the evidence table: `verify` does not yet say which outside results a problem was compared with.
3. Certificates of optimality.
4. Models for vehicles with modes: touchdown and docking.
5. A checker for plans with attitude, whose equations have no exact solution between points.

A problem is done when B has evidence for all five steps and A passes on the same commit.

Three ideas come from pstack: [drive the real product and keep the evidence](https://github.com/cursor/plugins/blob/main/pstack/skills/create-verification-skill/SKILL.md),
[a check that has never failed proves nothing](https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md), and
[ask what else a number could be measuring](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-explain-the-number/SKILL.md).
