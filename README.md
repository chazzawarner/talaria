# Talaria

A library for posing, running and checking spacecraft guidance problems. So far: Mars powered
descent, touchdown on legs, docking, landing with position and attitude planned together,
and orbital rendezvous. Physics comes from
[Basilisk](https://github.com/AVSLab/basilisk), called directly from Rust. Next:
[more problems](docs/problems.md) ([plan](docs/plan.md)).

A declared lander, a standalone G-FOLD-style guidance package, an independent truth
simulation, checks and exportable records for every run, and an optional 3D replay viewer.

![Published large-divert case, replayed](docs/images/overview.png)

Research code on synthetic vehicles. Point mass, flat Mars, no atmosphere, ideal navigation,
instant thrust steering. It says nothing about flight readiness.

## Use

Needs [uv](https://docs.astral.sh/uv/), Rust 1.95 or newer and a C++20 compiler. The first sync
builds Basilisk from source in this repository, in under a minute.

```sh
uv sync --all-groups
uv run talaria run scenarios/mars_descent_min_fuel.yaml     # solve, fly, check, record
uv run talaria run scenarios/mars_descent_min_fuel.yaml --guidance polynomial
uv run talaria run scenarios/mars_touchdown.yaml            # another problem, same commands
uv run talaria replay runs/<run>                            # re-execute and compare
uv run talaria export runs/* --out results.zip              # everything, in open formats
uv run talaria view runs/<run>                              # 3D replay (first build: minutes)
uv run talaria view runs/<run> -- --at 20 --screenshot out.png   # headless, opens no window
uv run pytest
(cd packages/basilisk && cargo test); (cd viewer && cargo test)
```

`run` exits 0 only if every check passes, 1 if the flight or the plan failed, 2 for bad input.
Each run directory holds `run.json` (everything replay and the viewer need), `manifest.json`
(commit, lockfile hash, versions) and `plots.png`. An export adds `report.md` (the physics simulated, its assumptions, every check),
`telemetry.csv`, `plan.csv`, `checks.csv`, the inputs, and a `summary.csv` across runs.

The same from Python:

```python
from pathlib import Path
import talaria_lab as lab

run = lab.execute(*lab.load(Path("scenarios/mars_descent.yaml")))
lab.export([lab.save(run, Path("runs"))], Path("results.zip"))
```

Problems after landing take one document: `lab.solve(yaml.safe_load(...))`.

## Layout

| Path | Holds | May depend on |
|---|---|---|
| `packages/contracts` | Typed states, problem, trajectory, protocols | numpy |
| `packages/gfold` | The guidance algorithm | contracts, CVXPY, Clarabel |
| `packages/scvx` | Guidance for position and attitude together | contracts, CVXPY, Clarabel |
| `packages/hcw` | Guidance for rendezvous in circular orbit | contracts, CVXPY, Clarabel |
| `packages/basilisk` | Basilisk's dynamics, as a Rust crate and a Python backend | contracts, vendored C++ |
| `packages/lab` | Schemas, cross-check plant, tracker, baseline, checks, CLI | contracts, basilisk, SciPy, Pydantic |
| `viewer` | Bevy replay of `run.json` | nothing above |
| `scenarios`, `assets/vehicles` | Declarative inputs | |
| `spikes` | Experiments that informed a decision | |

Guidance plugs in through the `talaria.guidance` entry-point group, or `talaria.attitude_guidance`
when it plans attitude too, or `talaria.impulsive_guidance` when it plans burns in orbit. Neither `lab` nor any
vehicle file names a guidance package.

## Documents

[Problems](docs/problems.md) · [Architecture](docs/architecture.md) · [Frames](docs/frames.md) ·
[Verification](docs/verification.md) · [Design review](docs/design-review.md) · [Mathematics](docs/math/pdg.md) ·
[Decisions](docs/decision-log.md) · [Plan](docs/plan.md) · [Results](docs/test-results.md) ·
[Open questions](docs/open-questions.md) · [Original handoff](docs/handoff/README.md)

## Licence

[MIT](LICENSE). The code in `packages/basilisk/vendor/` is not ours and keeps its own licences:
[ISC](packages/basilisk/vendor/basilisk/LICENSE) for Basilisk and mostly
[MPL 2.0](packages/basilisk/vendor/eigen/COPYING.README) for Eigen.
