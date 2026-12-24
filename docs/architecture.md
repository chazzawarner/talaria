# Architecture

**Proposed for approval, 2026-12-23.** "Now" is what runs today.

## One run

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/one-run-dark.svg">
  <img src="images/one-run-light.svg" alt="One run: a scenario becomes a problem, guidance plans it, checks pass the plan, the tracker flies it in Basilisk with only navigation feeding back, and the checked flight is recorded">
</picture>

This is a landing. Touchdown and docking plan nothing, and two problems fly open loop: see
[below](#now-and-next).

Three rules hold it together:

- Guidance sees the problem and its own prediction model, never the vehicle file or the physics.
- The true state reaches flight software only through navigation.
- Everything after a run reads the record. Nothing displays a value it computed itself.

## Now and next

| Part | Now | Next |
|---|---|---|
| Problem | Landing; touchdown, docking, landing with attitude and rendezvous, found by their scenario's `schema` in `talaria_lab.problems` | |
| Guidance | G-FOLD, polynomial, asked again in flight if the scenario says so; `scvx` for position and attitude together; `hcw` for burns in orbit; `dsouza` in closed form, for the Moon; Python plugins | Rust, checked against Python; Python plugins stay |
| Tracker, navigation | Point mass, ideal or with seeded errors. Landing with attitude and rendezvous fly open loop | A tracker for attitude; noise for the other problems |
| Physics | Basilisk's C++ in Rust, point mass; our analytic plant as its cross-check. Rotation and orbits too, from Rust or Python | |
| Contact | Basilisk's MuJoCo layer: sprung joints, contact, latches | |
| Checks | Each problem's own, in every run. `talaria verify` adds [formal ones](../formal/README.md) where they apply | Formal checks for problems besides descent: see [verification](verification.md) |
| Campaigns | Any problem, any number varied, in parallel: pass rate, intervals, landing zone | |
| Record | `run.json` and export zip. Landing has its own format; the rest share `talaria.record/1` | |
| Explaining | Each problem states its goal and equations, and each file the source of its numbers, for `describe` and the app | |
| UI | [Tauri and React](adr/0008-workstation-frontend.md), reading records only | |

## What five problems share

They share the outside: one scenario file, one record, one list of checks, the same `run`, `replay`,
`export`, and one way to find guidance by name. A new problem is one file in `talaria_lab.problems`
and a line in its registry. Rendezvous needed one thing more: navigation that reports a relative state.

They do not share the inside. Each kind of guidance has its own problem, plan and protocol: thrust
over time, thrust with attitude, a list of burns. Touchdown and docking plan nothing. One type for all
would be mostly optional fields, so we did not make one. Each problem also writes its own flight loop.
The three open-loop or contact loops look alike and are short; merging them can wait for a sixth.

What had to change: `contracts` became several files; landing's record, which assumed a vehicle and a
tracker, could not be reused, so there are two formats; and Basilisk's rotation and orbits had to be
reachable from Python.

## Planning again in flight

`executive.py` decides which plan is flown while the next is worked out. It asks for a plan from where the lander will be a
little later, and takes the answer only if it comes in time, starts and ends when asked, and passes every check. Otherwise
the lander keeps the plan it has, which stays valid to its own end. A [TLA+ model](../formal/tla/Replanning.tla) covers every order
in which answers can arrive, and was written first.

## What uses what

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/packages-dark.svg">
  <img src="images/packages-light.svg" alt="The command line, scripts and app use lab; lab finds gfold, scvx and hcw by name and imports dsouza, basilisk and contracts">
</picture>

## MuJoCo

We need the MuJoCo **library**, not a Rust crate for it. Basilisk's layer calls MuJoCo itself, and
two callers would mean two owners of one simulation. The library must be the version Basilisk pins,
3.17.0. It comes from the `mujoco` package on PyPI, which holds the library and its headers.

`mujoco-rs` 7.2.1 targets the same version, and would suit using MuJoCo without Basilisk. Its recent
releases add terms to the usual MIT or Apache licence, reserving text mining and AI training. Read
them before adopting it.
