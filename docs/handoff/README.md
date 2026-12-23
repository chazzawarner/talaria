# Spacecraft Lab — Codex engineering handoff

## Vision
Build an open, modular spacecraft GNC experimentation environment: STK-like mission context, Simulink-like typed node graphs, and engineering-grade dynamics/contact simulation. Start with Mars powered descent; eventually support orbital rendezvous, tumbling-target capture, docking, composite deorbit and reusable booster recovery. Use generic/public vehicle models, not employer proprietary data.

## Start here
Read `AGENTS.md`, `ARCHITECTURE.md`, `MARS_GFOLD.md`, `ROADMAP.md` and `REFERENCES.md`. Treat these as a proposed design, not an immutable specification. Record architectural decisions and evidence as you prototype. No existing repository or implementation is assumed.

## First outcome
A reproducible command-line Mars lander experiment with a separately packaged G-FOLD-style guidance implementation, declarative craft and scenario, independent truth propagation, telemetry, plots and automated tests. Demonstrate that guidance can run without Basilisk and that the simulation can replace guidance without changing the vehicle. Then add a minimal node-based editor and Basilisk integration as the MVP.

## Non-goals initially
Flight qualification, exact SpaceX digital twins, full EDL, terrain rendering, high-fidelity contact, distributed execution, universal optimisation language, custom physics engine. Do not mistake a visually convincing landing for verified numerical performance.
