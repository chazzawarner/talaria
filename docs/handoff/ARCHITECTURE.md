# Architecture and interface control draft

## Dependency direction
```mermaid
flowchart TD
  V[Vehicle definition] --> C[Scenario compiler]
  E[Environment] --> C
  M[Mission and problem] --> C
  G[Module graph] --> C
  C --> B[Backend adapter]
  C --> P[Prediction model and OCP]
  P --> A[Guidance algorithm]
  B --> T[Truth state]
  T --> S[Sensors]
  S --> N[Navigation]
  N --> A
  A --> R[Reference trajectory]
  R --> K[Controller]
  K --> L[Allocation]
  L --> B
  T --> Q[Verification and telemetry]
  A --> Q
```
All core packages depend on shared contracts; only adapters depend on concrete backends. Mission executive manages phases, guards, aborts and fallback. The graph compiler is the composition root.

## Canonical objects
- VehicleDefinition: immutable versioned physical graph of bodies, frames, joints, geometry, devices, resources and named interfaces. Stable IDs; explicit attachment and kinematic relationships. Separate visual/collision meshes. Start with one rigid body, one tank, one ideal thrust-vector actuator; extend only as needed.
- VehicleInstance: definition reference plus initial state, resource levels, health and configuration. Multiple instances may share one definition.
- CapabilityModel: nominal/estimated mass properties, control envelope, actuator constraints, rate limits and available resources. Runtime health updates are distinct from design data. For fixed thrusters, achievable wrench is B u with bounds; do not assume arbitrary 3-axis thrust for a real engine.
- Environment: gravity, atmosphere, terrain, ephemerides and frame service; selectable fidelity.
- Mission: participants, objectives, phases, guards, success/abort criteria; not solver settings.
- PredictionModel: state/control schema, dynamics, derivatives, scaling, discretisation support. Independent from truth engine; can use estimated parameters. Quaternion states need manifold-aware operations later.
- OptimalControlProblem: initial estimate, prediction dynamics, typed objectives/constraints, terminal set, time horizon and parameters. Distinguish problem, transcription, algorithm and numerical solver.
- Experiment: scenario, graph, initial conditions, uncertainty distributions, seed, duration, fidelity and version manifest.

## Minimal typed ports
| Contract | Producer → consumer | Required semantics |
|---|---|---|
| TruthState | physics → sensors/verification | entity, epoch, frame, pose/velocity, mass |
| NavigationState | estimator → guidance/control | estimate, epoch, validity, optional covariance |
| TargetEstimate | estimator/mission → guidance | target frame, pose/velocity, prediction validity |
| CapabilitySnapshot | configuration/health → guidance/allocation | limits, estimated mass, version |
| GuidanceRequest | mission/context builder → guidance | problem, estimate, capabilities, horizon |
| GuidanceSolution | guidance → controller/executive | status, trajectory, diagnostics, validity |
| WrenchCommand | controller → allocation | force/torque, frame, application point, expiry |
| ActuatorCommand | allocation → physics | actuator ID, mode, value, timestamp, expiry |
| Event/Health | modules → executive/logger | source, severity, timestamp, reason |

Define SI units and frame conventions explicitly; use integer simulation ticks or nanoseconds, separate absolute epoch/time scale. State vectors have named layouts, not arbitrary arrays. Distinguish velocity expressed in a rotating frame from derivative of rotating-frame coordinates. Define quaternion ordering and active/passive convention. Define trajectory interpolation, extrapolation prohibition, validity and stale-data handling.

## Interfaces (Python sketch; refine with tests)
```python
class GuidanceAlgorithm(Protocol):
    def requirements(self) -> Requirements: ...
    def solve(self, request: GuidanceRequest) -> GuidanceSolution: ...
    def reset(self) -> None: ...


class PredictionModel(Protocol):
    def dynamics(self, t, x, u, params): ...
    def jacobians(self, t, x, u, params): ...


class SimulationBackend(Protocol):
    def initialise(self, scenario): ...
    def step_until(self, tick): ...
    def apply_commands(self, commands): ...
    def read_truth(self): ...
    def close(self): ...
```
Use immutable snapshots where practical. Separate solver API from scheduled guidance module. Support trajectory, setpoint, wrench and direct actuator outputs as distinct port types, not an untyped union everywhere. Support warm starts and explicit infeasible/timeout/numerical failure states. Offline synchronous solving does not establish real-time feasibility.

## Node/plugin model
A module manifest declares ID, version, entry point, configuration schema, input/output ports with schema versions, execution period, required capabilities and optional deadline. A graph lists instances and edges. Validate port types, units, frame compatibility, required inputs, single writers, capability compatibility and zero-delay cycles. Feedback loops are legitimate with explicit state/delay semantics. Deterministic ordering for simultaneous tasks. Use Python entry points or explicit registry initially; trusted local plugins only. No arbitrary remote code execution. Persist graph separately from visual node positions. A GUI is an editor for the same validated graph used by CLI, never a second runtime.

## Basilisk / MuJoCo
Basilisk-first candidate for mature simulation scheduling, messages, spacecraft hub, state/dynamic effectors, sensors and Monte Carlo. Investigate native MuJoCo integration before building any co-simulation. Reproduce upstream docking/landing examples if present in the pinned release. For each phase assign one owner per integrated degree of freedom; never integrate the same pose twice. Check frame transformations, external gravity, mass/inertia changes, actuator mapping, contact impulses, time stepping and conservation. If integration is unsuitable, use separate backends initially rather than loosely coupling two engines. Keep Basilisk messages inside adapters; map native SCStates/NavTrans/NavAtt/force/torque messages as supported by actual APIs.

## Suggested layout
```
packages/contracts/
packages/vehicle/
packages/optimal_control/
packages/guidance_gfold/
packages/prediction/
packages/runtime/
packages/backends_analytic/
packages/backends_basilisk/
packages/plugins/
assets/vehicles/
scenarios/
benchmarks/
tests/
studio/
docs/adr/
```
Avoid creating empty packages merely to match this layout. Start with one workspace and split at demonstrated boundaries.
