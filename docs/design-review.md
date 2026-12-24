# Design review of the handoff pack

> Written before the workstation direction. Since then [ADR 8](adr/0008-workstation-frontend.md)
> chose Tauri and React over Bevy for any interface, and [ADR 10](adr/0010-library-first.md)
> made the library the product, with Basilisk linked into Rust and the interface optional. The mathematical findings are unaffected.

23 December 2026. Upstream code was read and run, not taken from documentation.

## Verdict

The central idea is right: keep vehicle, problem, prediction, algorithm and truth apart. The
pack over-specifies interfaces that nothing yet uses, and has a few numerical traps, two of
which would have produced convincing wrong results.

## Mathematical and numerical issues

1. **The position and speed gates are not independent.** The pack asks for terminal error within
   1 m and 0.5 m/s, and stops the run at ground crossing. A lander decelerating at *a* that is
   *h* low touches down at √(2ah): at 10 m/s², 1 cm low is 0.45 m/s and 1 m low is 4.5 m/s. We
   saw this. A proportional-derivative tracker missed by 5 cm and hit at 5.3 m/s. The tracker
   needs integral action, and a real design needs a terminal descent phase.
2. **The nominal case does not discriminate.** At the proposed fixed 50 s, optimal guidance and
   a closed-form polynomial differ by 9 *grams* in 147 kg. The best final time is 23.4 s and
   uses 92.8 kg, against 97.7 kg for the polynomial. Comparisons need the time searched.
3. **The lower thrust bound needs no approximation.** `σ ≥ Tmin e^-z` is already convex.
   Clarabel supports the exponential cone directly; the published Taylor form suited solvers
   without one. Only the upper bound is non-convex. See [the mathematics](math/pdg.md).
4. **The published expansion point has a limited domain.** `ln(m0 - α Tmax t)` is undefined once
   full thrust would have burnt the whole vehicle. Upstream `gfold` computes it unguarded.
5. **Node-only constraints leak between nodes.** With zero-order hold this is avoidable
   exactly, rather than detected afterwards.
6. **Solver infeasibility was ambiguous.** A conservative approximation can be infeasible when
   the real problem is not. An outer relaxation now separates the cases.
7. **A published parameter is inconsistent.** The mass-flow constant printed in Blackmore et al.
   (2010) does not reproduce that paper's own fuel figures. See
   [below](math/pdg.md#the-published-benchmark).

## Architecture: what was cut or changed

| Proposed | Now | Why |
|---|---|---|
| `PredictionModel` with `dynamics` and `jacobians` | A data type naming the model and its parameters | Convexification needs structure, not callbacks. Add callbacks with the first algorithm that linearises (SCvx) |
| `GuidanceAlgorithm.requirements()`, `reset()` | `solve(problem)`, pure | Nothing consumed the first; no state to reset |
| `GuidanceRequest` wrapping problem, estimate, capabilities | One `PoweredDescentProblem` | One consumer, one object |
| Generic OCP objectives and constraints | A concrete powered-descent problem type | A second problem family should show what is common |
| `WrenchCommand` then allocation then `ActuatorCommand` | `ThrustCommand` | A point mass with an ideal engine has nothing to allocate |
| Vehicle as a graph of bodies, frames and joints | A small typed schema | One body. Answers the pack's first review question |
| Nine or more packages | Three | Split where a dependency must be prevented |
| Rerun for playback, avoid a 3D engine | Bevy, read-only | [ADR 6](adr/0006-bevy-viewer.md), since superseded |
| Seed in the scenario | None yet | Nothing is random; an unused seed would imply otherwise |
| Graph compiler, manifests | Python entry points | Two plugins prove interchangeability. The graph is MVP work |

Kept as proposed: separate truth and navigation types, integer time, explicit frames, command
expiry, structured failure, analytic truth first, Basilisk behind an adapter.

## Integration risks

- **Basilisk's `ExtForceTorque` applies force without burning mass.** Ideal thrust needs a
  `FuelTank` fed by a mass-flow message, or a real thruster model.
- **Basilisk's fuel output lags the state by one task step** in the wiring tested. An adapter
  must align timestamps or it will report a mass error of flow × step.
- **Basilisk gravity is a central body.** Flat constant gravity differs by 0.21 m over a 25 s
  fall. That is small, but it is a model difference and must not be tuned away.
- **MuJoCo inside Basilisk means one engine, not two.** Its body mass can deplete, but the centre
  of mass stays fixed and inertia scales with mass. That matters for slosh or tall tanks.
- **CVXPY hides solver detail.** 1.10 drops Clarabel's residuals, so we go one layer down. Its
  version is pinned and that call is the first thing to check on upgrade.

## Upstream inspection

| Project | Examined | Licence | Finding | Use |
|---|---|---|---|---|
| [Basilisk](https://github.com/AVSLab/basilisk) | `afdd5e7`; wheel `bsk` 2.13.0 run | ISC | Native arm64 wheel, **with** the MuJoCo integration. Matches the rocket equation to about 1e-9 m. Upstream docking and asteroid-landing scripts ran without error; their physics was not checked. Also carries Rust module templates | Main physics backend, C++ linked into Rust. No fork |
| [MuJoCo](https://github.com/google-deepmind/mujoco) | `f24856e`, 4.2.0 | Apache-2.0 | Basilisk pins its own 3.17.0 | Through Basilisk, when contact is needed |
| [Clarabel](https://github.com/oxfordcontrol/Clarabel.rs) | `e9dbd5a`, 0.11.1 | Apache-2.0 | Second-order **and exponential** cones, Rust and Python | Adopted |
| [samutoljamo/g-fold](https://github.com/samutoljamo/g-fold) | `92be5b6`, 0.3.2 | MIT | Sound first-order-hold implementation, tested against CVXPY. Constraints at nodes only; errors are strings; accepts `AlmostSolved` silently | Independent oracle in tests. Candidate base for a Rust package |
| [jonnyhyman/G-FOLD-Python](https://github.com/jonnyhyman/G-FOLD-Python) | Licence only | GPL-3.0 | Incompatible with permissive reuse | Not read, not used |
| [EmbersArc/SCvx](https://github.com/EmbersArc/SCvx) | `6476c39` | MIT | Dormant since 2020, readable | Reference for 6-DOF later |
| [rocket_hover_land_sim](https://github.com/lzyang2000/rocket_hover_land_sim) | `43894a5` | **None** | No permission to reuse | Ideas only |
| [Bevy](https://bevy.org) | 0.19.1 | MIT or Apache-2.0 | 0.20 needs Rust 1.97.1; 0.19 builds on 1.95 | Interim viewer, since deleted |

Not examined, because nothing here needs them yet: Chrono, Drake, Trick, JEOD, 42, ANISE,
SPICE, acados, React Flow.

## Reuse or build

**Reused:** Clarabel, CVXPY, SciPy integration, Pydantic; `gfold` and CasADi/IPOPT as oracles.
**Built:** contracts, the bracketed convexification, checks, tracker, run record, viewer.
**Deliberately not built:** a second physics engine, a contact model, a scheduler, a message bus.
Basilisk already has all four.
