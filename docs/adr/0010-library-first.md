# 10. A library first, with Basilisk linked into Rust

**Accepted, 2026-12-23.** Supersedes [ADR 9](0009-rust-host-basilisk-worker.md). Demotes
[ADR 8](0008-workstation-frontend.md) to an optional extra.

## Decision

- The product is a library for posing, running and checking spacecraft guidance problems. The CLI
  and any interface are thin users of it. Nothing in it needs a window.
- **A run is the unit of work.** It records its inputs, the equations and assumptions simulated,
  telemetry, plan and checks, and exports to one zip of open formats: Markdown, YAML, CSV, JSON, PNG.
- **Rust calls Basilisk's own C++ in process,** through a small C shim, from pinned and unmodified
  source. No fork, no Python at run time.
- Still true from ADR 9: no Rust integrator or spacecraft model, and Python is the reference that
  Rust must match.

## Why

The owner's purpose is running these problems and exporting the results; the interface only shows
them. ADR 9 chose a Python worker because Basilisk has no supported Rust interface. The owner
questioned the 254 MB install, and [a spike](../../spikes/basilisk-native) showed that most of it is
avoidable. The largest file, 96 MB, is generated Python bindings for message types.

| | Python worker | Linked C++ |
|---|---|---|
| Size | 254 MB, plus Python and its packages | 0.83 MB, whole spike program |
| Cost per tick | about 64 µs for the pipe alone | about 2 µs, physics included |
| Difference from the analytic plant, same commands | not measured | 2.9e-7 m, 5.9e-9 m/s over 3915 ticks |

Twenty-seven upstream files compile in about 4 s. None needed a patch.

## Costs

- Basilisk's C++ is not a stable public interface. We pin a commit, and every upgrade reruns the
  comparison.
- Only the modules we compile are available. Each new one means more shim code.
- A crash in Basilisk ends our process. Batches should run in child processes if that matters.
- Building needs a Rust and a C++ compiler. The source is vendored in `packages/basilisk`: 9 MB,
  mostly Eigen's headers.
- Contact needs the 11.6 MB MuJoCo library, at the version Basilisk pins. Basilisk's MuJoCo layer runs
  from Rust, but ignores gravity set in the scene file, so we must supply it.
- First built on macOS only, by the owner's choice. Built and tested on Linux since 2026-12-24.

## Alternatives

- *Fork Basilisk.* Nothing needs changing, so a fork would only add merging. Its ISC licence allows
  one if that changes.
- *Python worker.* Kept as a cross-check, and as a route for guidance written in Python.
