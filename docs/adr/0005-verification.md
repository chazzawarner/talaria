# 5. Every plan is checked independently, every run

**Accepted, 2026-12-23.**

Solver status is not evidence. Each run:

1. samples every constraint 20 times per interval, on the returned trajectory;
2. flies the planned force open loop through the plant equations, not the optimiser's;
3. flies closed loop and applies the scenario's gates.

The first two judge guidance, the third the whole loop. All appear in `run.json` with their limits,
and the exit code reflects them. The test suite adds closed-form plant solutions, published
figures, and two outside implementations: `gfold` (Rust) and a non-convex transcription in IPOPT.

A plan that fails is not flown. There is no fallback guidance yet, so the outcome is
`guidance_failed`.
