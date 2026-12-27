<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="ui/brand/talaria-wordmark-on-dark.svg">
    <img src="ui/brand/talaria-wordmark-on-light.svg" alt="Talaria" width="360">
  </picture>
</p>

<p align="center">Pose, fly and check spacecraft guidance problems.</p>

<p align="center">
  <a href="https://github.com/chazzawarner/talaria/actions/workflows/ci.yml"><img src="https://github.com/chazzawarner/talaria/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://codecov.io/gh/chazzawarner/talaria"><img src="https://codecov.io/gh/chazzawarner/talaria/branch/main/graph/badge.svg" alt="Coverage"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/chazzawarner/talaria" alt="Licence: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.13-3776ab?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/rust-1.95%2B-b7410e?logo=rust&logoColor=white" alt="Rust 1.95 or newer">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-555" alt="Platforms: macOS and Linux">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/mars_touchdown-dark.png">
  <img src="docs/images/mars_touchdown-light.png" alt="The Talaria app replaying a lander just before its legs touch a slope on Mars">
</picture>

Talaria is a library. You describe a mission in one file; it plans the manoeuvre, flies it in an
independent simulation, checks every limit and records the result. The physics is
[Basilisk](https://github.com/AVSLab/basilisk), called directly from Rust, with MuJoCo for contact.

- **Plans are checked before they fly.** A solver saying "solved" is not enough: every limit is worked
  out again, between the solver's points as well as at them.
- **Runs repeat.** Each one records its inputs, versions, telemetry and checks. `talaria replay` flies it
  again and compares every value.
- **Guidance is a plugin.** [Bring your own algorithm](docs/make-your-own.md) and judge it on the same problems.
- **One flight is luck.** `talaria campaign` flies a scenario hundreds of times with its numbers varied, and reports how
  often it works, with intervals and a landing zone.
- **No window needed.** A desktop app shows recorded runs; everything works without it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/one-run-dark.svg">
  <img src="docs/images/one-run-light.svg" alt="One run: a scenario becomes a problem, guidance plans it, checks pass the plan, the tracker flies it in Basilisk with only navigation feeding back, and the checked flight is recorded">
</picture>

> [!NOTE]
> This is research code, with both synthetic cases and civilian mission demonstrations. Navigation is often idealised;
> environmental models and vehicle assumptions vary by scenario. The source, evidence and limits are documented for each mission.
> It says nothing about whether anything is ready to fly.

## Problems

| | |
|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/mars_descent_min_fuel-dark.png"><img src="docs/images/mars_descent_min_fuel-light.png" alt="A powered descent inside its glide slope"></picture><br>**Powered descent** on least propellant | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/szmuk2018_out_of_plane-dark.png"><img src="docs/images/szmuk2018_out_of_plane-light.png" alt="A curved landing with attitude, thrust and turn rate plotted"></picture><br>**Landing with attitude**, position and pointing planned together |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/docking-dark.png"><img src="docs/images/docking-light.png" alt="Two spacecraft approaching to dock"></picture><br>**Docking** of two free craft: touch, latch and hold | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/carter1991_case3-dark.png"><img src="docs/images/carter1991_case3-light.png" alt="A rendezvous path with its four burns"></picture><br>**Rendezvous** in orbit on least fuel |

Each is checked against something we did not produce:

| Problem | Compared with |
|---|---|
| Powered descent | Blackmore et al. 2010, and two other solvers within 0.2% |
| Touchdown on legs | Weight at rest, and tipping angles worked out by hand, within 1° |
| Docking | Conservation of momentum, and impacts worked out by hand |
| Landing with attitude | Szmuk and Açıkmeşe 2018, and a second solver |
| Rendezvous | Carter 1991, two cases within its rounding |
| [Landing on the Moon](docs/blue-ghost.md) | Blue Ghost Mission 1's real altimeter from 48 m down, 0.22 m rms, partly by construction |
| [Docking with the station](docs/crew-dragon.md) | Ranges read from NASA's video of Crew Dragon Demo-2, mostly by construction, and the docking standard's limits |
| [Caught by a tower](docs/starship.md) | Altitudes and engine changes read from SpaceX's webcast of Starship flight 15, 13 m rms, partly by construction |
| [Filling a Starship in orbit](docs/starship-refuelling.md) | No flight: none has done it yet. Conservation of mass and momentum, Euler's turbine equation, and settling times seen on Centaur, loosely |
| [Orion docking with Starship](docs/artemis-iii.md) | No flight: planned for 2027. NASA's plan and studies, the docking standard's limits, and sums by hand |
| [ClearSpace-1 catching PROBA-1](docs/clearspace-1.md) | No flight: planned for 2030. The 3°/s it is designed for, Euler's equations, and sums by hand |
| [Landing Perseverance](docs/perseverance.md) | Mars 2020's reconstructed path, 8.5 m rms, partly by construction, and its propellant, to 3.6% |

[Results](docs/test-results.md) has the numbers and their caveats. Some of the 2018 paper's inputs are not
printed and had to be inferred, so part of that match is by construction.

## How often it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/campaign-dark.png">
  <img src="docs/images/campaign-light.png" alt="A campaign of 1000 landings: tubes round the mean path that hold 50 and 95 percent of flights, where each came down, zones holding 50, 95 and 99 percent, the pass rate with its interval, and the failures">
</picture>

A thousand descents with noisy navigation, planning again in flight, from varied starts, with an engine and gravity that are not
quite as expected: 98.8% land inside their limits (95% interval 97.9% to 99.3%). All 12 failures have an engine at least 4.7%
weak, against a reserve of 5%. The errors are [chosen, not measured](docs/test-results.md#a-thousand-landings).

## Understand a run

| | |
|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/problem-dark.png"><img src="docs/images/problem-light.png" alt="The Problem view: landing with attitude in the standard form, and a drawing of its start, target and limits"></picture><br>**Problem:** what is being solved, in the standard form | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/craft-dark.png"><img src="docs/images/craft-light.png" alt="The Craft view: the Blue Ghost lander with its engines and centre of mass marked, over a tree of its parts"></picture><br>**Craft:** what flies, part by part |

## Quick start

You need macOS or Linux, [uv](https://docs.astral.sh/uv/), Rust 1.95 or newer and a C++20 compiler. The first
`uv sync` builds Basilisk from the source in this repository.

```sh
git clone https://github.com/chazzawarner/talaria && cd talaria
uv sync --all-groups
uv run talaria run scenarios/mars_touchdown.yaml     # plan, fly, check, record
uv run talaria replay runs/<run>                     # fly it again and compare
uv run talaria export runs/* --out results.zip       # everything, in open formats
uv run talaria describe scenarios/docking.yaml       # the problem's equations, with its numbers
uv run talaria campaign campaigns/mars_descent.yaml  # fly it 200 times, varied
uv run talaria verify scenarios/mars_descent.yaml    # all the evidence, formal checks included
```

`run` exits 0 only if every check passes, 1 if the plan or the flight failed, and 2 for bad input. There
are 28 [scenarios](scenarios); nine are meant to fail. The [scenario catalogue](docs/scenario-catalogue.md)
separates synthetic examples, published benchmarks, and complete civilian mission demonstrations. The developer tutorial in
[`examples/`](examples) is separate. PASS describes the scenario's own checks, not flight qualification.

`verify` uses two optional tools, a model checker and a proof checker. `talaria verify --setup` fetches them, a 700 MB download that takes 3.3 GB, into
`~/.cache/talaria`. Without them it says which checks were not run. [More](formal/README.md)

To see runs in the desktop app, which needs [Node](https://nodejs.org) and has only been used on macOS:

```sh
cd ui && npm install && npm run app
```

From Python:

```python
from pathlib import Path

import yaml
from talaria_lab import execute, load, save, solve

# Powered descent takes a scenario and a vehicle.
run = execute(*load(Path("scenarios/mars_descent.yaml")))
print(run.outcome, run.passed)
save(run, Path("runs"))

# Every other problem takes one document.
record = solve(yaml.safe_load(Path("scenarios/docking.yaml").read_text()))
print(record.outcome, record.results["contact_closing_m_s"])
```

A run is a folder: `run.json` holds everything, `manifest.json` the commit and versions, and `plots.png` a
summary. An export adds a readable report and CSV files.

## Layout

| Path | Holds |
|---|---|
| `packages/lab` | Problems, checks, records, export and the command line |
| `packages/contracts` | The types guidance and simulation share; depends only on numpy |
| `packages/gfold` | Guidance for powered descent |
| `packages/scvx` | Guidance for position and attitude together |
| `packages/hcw` | Guidance for rendezvous in a circular orbit |
| `packages/dsouza` | Closed-form guidance for landing |
| `packages/basilisk` | Basilisk's dynamics, as a Rust crate and a Python module |
| `ui` | The desktop app for recorded runs |
| `scenarios`, `assets/vehicles`, `campaigns` | What to fly |
| `examples` | A craft, a scenario and an algorithm to copy |
| `formal` | The model and the proofs behind `talaria verify` |
| `assets/sites` | Real places |

Guidance packages never import the lab or a simulator. They plug in through entry points:
`talaria.guidance`, `talaria.attitude_guidance` and `talaria.impulsive_guidance`.

## Documents

- **Start here:** [Scenario catalogue](docs/scenario-catalogue.md), [Problems](docs/problems.md), [Architecture](docs/architecture.md), [Frames](docs/frames.md)
- **Build on it:** [Make your own](docs/make-your-own.md), [Interfaces](docs/interfaces.md), [Input fields](docs/scenario-fields.md),
  [Record interchange](docs/record-interchange.md)
- **Evidence:** [Results](docs/test-results.md), [How it is verified](docs/verification.md), [Mathematics](docs/math/pdg.md)
- **Design proposal:** [Editor discovery](docs/editor-design.md) (read-only evidence map, not implemented)

## Development

```sh
uv run ruff check . && uv run mypy packages && uv run pytest
(cd packages/basilisk && cargo test)
uv run pytest -m example     # flies every scenario whole; GitHub does this each night
```

Ordinary PRs exclude tests marked `example`; the complete scenario suite runs in the separate nightly or manual
[Examples workflow](.github/workflows/examples.yml). Browser tests show recorded fixtures, not fresh full simulation runs.

The app has [its own checks](ui/README.md#checks). [AGENTS.md](AGENTS.md) holds the working rules, for people
as well as agents.

## Licence

[MIT](LICENSE). The code in `packages/basilisk/vendor/` is not ours and keeps its own licences:
[ISC](packages/basilisk/vendor/basilisk/LICENSE) for Basilisk and mostly
[MPL 2.0](packages/basilisk/vendor/eigen/COPYING.README) for Eigen.
