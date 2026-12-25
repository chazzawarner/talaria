# Plan

Each phase ends with evidence and a review.

## Phase 1: vertical slice (done)

Results in [test-results.md](test-results.md).

| Gate | Limit | Status |
|---|---|---|
| Propagated plan reaches the target | 1 cm, 1 cm/s | Met |
| Closed-loop terminal error | 1 m, 0.5 m/s | Met |
| Constraints between nodes | 1 mm, 1e-5 of Tmax | Met |
| Relaxation gap | 1e-4 of Tmax | Met |
| Published benchmark | 0.5 kg | Met, with an inferred constant |
| Independent implementations agree | 0.2% | Met, two |
| Same vehicle, two algorithms, no edits | | Met |
| Infeasible case flies nothing | | Met |
| Replay reproduces telemetry | 1e-6 | Met, bit for bit on one machine |

Reordered the same day: the [first five problems](problems.md), built in order, with the UI alongside.
Linux waited until 2026-12-24. Shape: [architecture](architecture.md). Limits below are proposals until measured.

## Phase 2: common ground

1. **Run records and export** (done).
2. **Ordinary testing of our own code** (done): [what every change must meet](verification.md).
   `talaria verify`, campaigns, TLA+ and Lean followed on 2026-12-24.
3. **Basilisk as the real backend** (done), including what the spike left out: partial last ticks,
   propellant running out mid-tick, locating ground contact. Gate: within 1 mm and 1 mm/s of the
   analytic plant, commands replayed open loop. Measured: 1e-11 m.

## Phase 3: problems 2 to 5 (done)

One at a time, each to its ["done means"](problems.md#done-means). All are done. The Rust
library grows with them: each piece moves once, against Python.

Landing gained replanning, seeded noise and dispersions on 2026-12-24.

| Gate | Status |
|---|---|
| 1 cm to 1 m of height error leaves touchdown under 1 m/s | Met |
| A failed replan never leads to an expired command being flown, modelled in TLA+ first | Met, for any plan offered at any time |
| 1000 seeded runs with every failure explained | Met: 12 failures, all a weak engine |

## Alongside: the UI

[ADR 8](adr/0008-workstation-frontend.md). Reads recorded runs and adds nothing to them. Gates: a
failed run cannot be mistaken for a pass; viewport, plots and timeline always show the same instant;
the largest run opens within 1 s. It has replaced the Bevy viewer.

## Later

[Keep-out zones](keep-out-zones.md) in rendezvous: proposed, not started.

Noise and feedback for landing with attitude and rendezvous, the app on a real Linux desktop, booster recovery, hardware in the loop.
