# 3. Analytic truth now, Basilisk next, no co-simulation

**Accepted, 2026-12-23. Extended by [ADR 10](0010-library-first.md):** Basilisk becomes the
main backend, and the analytic plant its cross-check.

The point-mass plant is small and is checked against closed-form solutions. It is written
in physical variables and shares no code with guidance.

[The spike](../../spikes/basilisk/powered_flight.py) shows that the `bsk` 2.13.0 wheel runs on
macOS arm64 and reproduces the rocket equation, with mass depletion, to about 1e-9 m. Basilisk is
therefore the chosen second backend. Its wheel includes a MuJoCo integration, so contact and
articulation go through that. We will not couple two engines ourselves.

Costs an adapter must handle: thrust and mass flow are wired separately, fuel output lags one step,
and gravity is central rather than flat.
