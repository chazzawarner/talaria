# Formal tools

Two optional programs that answer questions tests cannot. `talaria verify` runs both on any scenario or
recorded run, beside our own checks, and says "not run", with the reason, for whatever does not apply.

```
uv run talaria verify --setup                        # once: fetches TLC and Lean into ~/.cache/talaria
uv run talaria verify scenarios/mars_descent_noisy.yaml
uv run talaria verify runs/mars_descent_noisy-…      # a run already recorded
```

| Question | Tool | Applies to |
|---|---|---|
| Can guidance make it fly the wrong plan, whatever it offers and whenever? | [`tla/Replanning.tla`](tla/Replanning.tla) | Any run in which guidance offered a new plan |
| Did this run do only what the model allows? | [`tla/Trace.tla`](tla/Trace.tla) | The same |
| Is every plan flown inside the glide slope, the engine's limits and its propellant at every instant? | [`checker/`](checker/Talaria/Checker.lean) | Point-mass landings with steady thrust between points |

The model assumes nothing about when or how guidance plans, and the checker takes its plans from the record, so a new
scenario or algorithm needs no new proof. A new kind of problem does need a new model or theorem.

## Why believe the checker

It works in exact fractions, and [`check_sound`](proofs/TalariaProofs/Sound.lean) proves that a plan it accepts is
safe at **every instant**, not only at its points. [`Bounds.lean`](proofs/TalariaProofs/Bounds.lean) proves the two
bounds G-FOLD rests on. These proofs need Mathlib (several GB), so they are built each night and not by `--setup`:

```
cd formal/proofs && lake exe cache get && lake build
```

## What they do not say

- The first question is asked of flights 7 ticks long, which is long enough for two plans to meet in every way.
- TLA+ says nothing about numbers or physics, or that `executive.py` matches the model. Checking recorded
  runs against it is evidence of that, not proof.
- Lean says nothing about the flight, only the plan. The slack it allows is 1 mm and 1e-5 of maximum thrust, the
  same as our other checks. It does not cover speed or tilt limits, and says so when a scenario has them.
- Reading the record into fractions (`checker/Main.lean`) and writing it (`formal.py`) are ordinary code, not proved.
