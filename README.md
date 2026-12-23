# Talaria

A modular testbed for spacecraft guidance. So far: one vertical slice, Mars powered descent.
A declared lander, a standalone G-FOLD-style guidance package, an independent truth
simulation, checks on every run, and a 3D replay viewer.

![Published large-divert case, replayed](docs/images/overview.png)

Research code on synthetic vehicles. Point mass, flat Mars, no atmosphere, ideal navigation,
instant thrust steering. It says nothing about flight readiness.

## Use

Needs [uv](https://docs.astral.sh/uv/); the viewer also needs Rust 1.95 or newer.

```sh
uv sync --all-groups
uv run talaria run scenarios/mars_descent_min_fuel.yaml     # solve, fly, check, record
uv run talaria run scenarios/mars_descent_min_fuel.yaml --guidance polynomial
uv run talaria replay runs/<run>                            # re-execute and compare
uv run talaria view runs/<run>                              # 3D replay (first build: minutes)
uv run talaria view runs/<run> -- --at 20 --screenshot out.png   # headless, opens no window
uv run pytest
(cd viewer && cargo test)
```

`run` exits 0 only if every check passes, 1 if the flight or the plan failed, 2 for bad input.
Each run directory holds `run.json` (everything replay and the viewer need), `manifest.json`
(commit, lockfile hash, versions) and `plots.png`.

## Layout

| Path | Holds | May depend on |
|---|---|---|
| `packages/contracts` | Typed states, problem, trajectory, protocols | numpy |
| `packages/gfold` | The guidance algorithm | contracts, CVXPY, Clarabel |
| `packages/lab` | Schemas, plant, tracker, baseline, checks, CLI | contracts, SciPy, Pydantic |
| `viewer` | Bevy replay of `run.json` | nothing above |
| `scenarios`, `assets/vehicles` | Declarative inputs | |
| `spikes` | Experiments that informed a decision | |

Guidance plugs in through the `talaria.guidance` entry-point group. Neither `lab` nor any
vehicle file names a guidance package.

## Documents

[Design review](docs/design-review.md) · [Mathematics](docs/math/pdg.md) ·
[Decisions](docs/decision-log.md) · [Plan](docs/plan.md) · [Results](docs/test-results.md) ·
[Open questions](docs/open-questions.md) · [Original handoff](docs/handoff/README.md)
