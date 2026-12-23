# Delivery plan

## POC — prove the seams
- Inspect upstream code and pin dependencies. Write ADRs for backend, language, state/frames, OCP representation and plugin contracts.
- Implement minimum contracts, synthetic vehicle/scenario validation, standalone G-FOLD-style package, independent point-mass truth backend, ideal navigation, simple tracking or feedforward and telemetry.
- CLI validate/run/replay; plots of altitude, trajectory, velocity, mass, thrust, constraint margins, solver diagnostics. Add tests and one baseline algorithm.
- Exit: evidence in MARS_GFOLD.md; fresh checkout reproducible. Review design before MVP. No GUI required.

## MVP — usable experimentation environment
- Add Basilisk adapter spike; reproduce a native example, compare equivalent free-flight model to analytic backend. If Basilisk cannot model required descent/mass behaviour, document gap and retain analytic backend rather than fake parity.
- Add typed plugin manifests and graph compiler; use built-in registry first. Validate bad ports, missing inputs, incompatible capabilities, timing and cycles. Add navigation/control/allocator modules and configurable rates.
- Add scenario editor and node graph with palette, typed handles, edge validation, inspector, run/stop, diagnostics and replay. Suggested web UI React + @xyflow/react; Python local service (FastAPI) or CLI subprocess with explicit job API. Rerun for spatial/temporal playback; avoid custom 3D engine initially. UI saves canonical scenario/graph; backend validates again. No arbitrary code execution via config.
- Add experiment runner, parallel Monte Carlo, Arrow/Parquet results and manifest (commit, dependency lock, hashes, seed, settings). Record truth and estimated states separately. Plot algorithm comparisons under identical conditions.
- Exit: user can select lander, swap guidance node, configure problem, run, inspect errors and export reproducible scenario; invalid graph blocked; headless CLI and UI produce equivalent experiment manifests/results.

## Next research increments
A. HCW rendezvous with generic chaser/target; reuse constraints and solver infrastructure, not necessarily G-FOLD assumptions. B. Free-floating two-body impact and articulated capture via verified Basilisk/MuJoCo integration; validate momentum, restitution, friction, timestep convergence and joint reaction. C. Touchdown contact with landing legs. D. Atmospheric booster recovery and 6-DOF SCvx/NMPC. E. SIL/HIL adapters and deadline-aware execution. Each increment must prove a new capability with a benchmark before broadening scope.

## Design review questions
- Is one canonical vehicle IR worth the complexity versus a small typed schema plus backend extensions?
- Which parameters can be safely projected into guidance capabilities? Which require explicit prediction model configuration?
- Can the pinned Basilisk release support desired mass depletion, Mars gravity, contact and frames? Which examples actually run on macOS arm64?
- How should trajectory semantics, scheduling and failure propagation work? How do we test no truth leakage?
- Which convex primitives are genuinely reusable across landing and rendezvous? What requires specialised transcription?
- What is the smallest graph that proves interchangeability without a generic workflow engine?
