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

That is the whole requirement for now. Everything below is direction, not current work.

## Later: the full framework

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
| Guidance to flight | Only a plan that passed every check is flown | Lying guidance, late guidance, crashing guidance |
| Command to physics | No command is applied outside its valid time | Tests now; **TLA+** once replanning exists |
| Physics to checks | A silent fault is caught | Known faults: no gravity, wrong mass flow, thrust 3% high |
| Whole run | Ends in exactly one outcome; "pass" only if every check ran and passed | **TLA+**, plus the tests above |
| Record | Holds what was flown; replay agrees; tampering shows | Replay and tamper tests |

Any new guidance or physics plugin must pass one shared set of tests before it is accepted.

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

**TLA+ is mostly for A.** Today the flight loop does one thing at a time, so tests cover its orderings.
That ends with replanning: a solver still running while old commands expire, an answer arriving for
a state long past, a failure mid-swap. Write the model *before* that code. Rules to check: one active
plan; no expired command; no late plan accepted for the wrong state; every run ends.

It returns in B where a vehicle has modes: touchdown (when may the engine be cut?) and docking
(approach, hold, abort, latch). Mars Polar Lander was most probably lost to exactly this kind of
fault: a false touchdown signal, remembered from leg deployment, shut its engines down in the air
([JPL board, 2000](https://www.cs.washington.edu/homes/leveson/accidents/mpl_report_1.pdf)).

**Lean is only for B.** Four claims in [our mathematics](math/pdg.md) carry weight in every run:

1. The tangent bound is safe: a plan satisfying it satisfies the true thrust limit.
2. The chord bound is generous: if that problem is infeasible, so is the original transcription.
3. The glide slope holds between nodes if the three control points satisfy it.
4. Checking thrust at one end of an interval covers the whole interval.

They are short, and written out by hand today. Proving that the relaxation itself is lossless is a
research project. We measure its gap on every run instead.

**Cheaper than either: check the solver's certificates.** With each answer Clarabel returns numbers
that prove it, optimal or infeasible. Checking them ourselves gives evidence for every run, not just
the theory. "Infeasible" is the one status we still take on trust, so this comes first.

Neither tool replaces the numerical steps. No proof would have caught Basilisk discarding gravity.

### Rules

1. **A check must be seen to fail.** Each has a test that breaks the thing it guards.
2. **Status is not evidence.** Not a solver's "solved", nor a simulator that returns without error.
3. **Limits come first,** with a reason, before the result is seen. They are not loosened to pass.
4. **Compare simulators without feedback.** Feedback hides model errors.
5. **Say what was not tested.** Results are pass, fail, blocked or not run.
6. **A model or proof names the code it describes,** and is revisited when that code changes.

### What to build, in order, when we get there

1. `talaria verify --self` for A: misbehaving plugins and known faults, each of which must be caught.
2. `talaria verify <problem>` for B: steps 1 to 4 in one evidence table, with anything not run.
3. Our own check of the solver's certificates.
4. The TLA+ model of a run with replanning, before replanning is written.
5. The four Lean proofs. Useful, but nothing waits on them.

A problem is done when B has evidence for all five steps and A passes on the same commit.

Three ideas come from pstack: [drive the real product and keep the evidence](https://github.com/cursor/plugins/blob/main/pstack/skills/create-verification-skill/SKILL.md),
[a check that has never failed proves nothing](https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md), and
[ask what else a number could be measuring](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-explain-the-number/SKILL.md).
