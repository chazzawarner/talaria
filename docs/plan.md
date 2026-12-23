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

## Phase 2: closed-loop realism

1. **Terminal phase.** Gate: 1 cm to 1 m of height error leaves touchdown under 1 m/s.
2. **Replanning** at a set rate, with a defined action on failure. Gate: an injected solver failure
   never leads to an expired command being flown.
3. **Noisy navigation**, seeded. Truth and estimate logged separately.
4. **Dispersions** over state, mass, thrust and gravity. Gate: 1000 runs, success fraction with a
   confidence interval, every failure explained, repeatable from the seed.

## Phase 3: Basilisk

Adapter behind `SimulationBackend`. Gate: flat-gravity case within 1 mm and 1 mm/s of the analytic
plant; the central-gravity difference reported separately; one owner for each integrated state.

## Phase 4: MVP

1. Typed ports and a small graph, once navigation and control are also interchangeable. Gate: wrong
   type, missing input, two writers and zero-delay loop are each rejected with a clear message.
2. Node editor over the same file the CLI runs. Gate: identical telemetry from both.
3. Viewer: overlay several runs, show dispersions, jump to failures.

## Later, each needing its own benchmark

6-DOF with successive convexification; touchdown contact through Basilisk's MuJoCo; rendezvous;
capture; booster recovery; hardware in the loop.
