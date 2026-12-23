# 9. A Rust host drives Basilisk in a separate process

**Superseded the same day by [ADR 10](0010-library-first.md):** Basilisk can be linked directly, so the
separate process is not needed. No Rust integrator, and Python as the reference, still hold.

Superseded [ADR 1](0001-python-first.md), extends
[ADR 3](0003-analytic-truth-first.md).

## Decision

- **Rust host:** scenarios, guidance, navigation, control, the command clock, checks and recording.
  One library behind both the desktop app and the CLI.
- **Basilisk worker:** a Python process that owns physical truth. It integrates, and nothing else
  does. MuJoCo contact comes through Basilisk's own integration.
- They exchange one command and one state per control tick, over a versioned protocol on
  stdin/stdout.
- **No Rust integrator, spacecraft model or scheduler for physics.** Basilisk has them.
- The Python packages become the reference that Rust must match. They are not retired.

## Why

The owner wants Rust for the application and wants to keep Basilisk rather than reimplement it.
Basilisk is C++ exposed to Python, with no supported Rust interface to its core, so a process
boundary is the cheapest honest join. It also contains crashes, lets one run per process give
parallel Monte Carlo, and keeps Basilisk replaceable.

[The spike](../../spikes/basilisk/step_through.py) put Basilisk behind the existing
`SimulationBackend` contract, unchanged:

| | |
|---|---|
| Largest difference from the analytic plant, closed loop, 2500 ticks | 1.4e-8 m, 1.8e-8 m/s, 2e-6 kg; [later explained](../test-results.md#basilisk) |
| A 50 s landing, in process | under 0.3 s |
| Round trip per tick across a pipe | 62 µs median, 109 µs at the 99th percentile |
| Worker start | 0.5 s |
| Wheels | macOS arm64; Linux x86_64 and aarch64 (glibc 2.28 or newer) |

## Alternatives

- *Guidance as a Rust module inside Basilisk.* Supported upstream since recently, and faster. But
  Basilisk would own the clock and the application, and could not be swapped later.
- *Our own Rust physics.* Easy for a point mass, then years of work for what Basilisk has.
- *Embed Python in the host.* Saves microseconds, and a crash takes the application with it.

## Costs

- The application must ship or fetch a Python runtime and Basilisk, 254 MB installed. Until a
  release is planned, developers use uv.
- Rust has no CVXPY, so the cone problem is assembled by hand. It is accepted only against Python.
- The adapter must handle what the spike does not: partial last ticks, propellant running out
  mid-tick, and locating ground contact, which Basilisk steps through.

Python guidance stays possible: a similar worker can host it, so research code need not be ported
before it can be compared.
