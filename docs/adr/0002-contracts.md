# 2. Minimum contracts

**Accepted, 2026-12-23.**

| Boundary | Contract |
|---|---|
| Vehicle definition → guidance | `Capability`: dry mass, thrust range, Isp, after reserve |
| Prediction model → guidance | `FlatGravityPointMass`: the type names the model, the fields its parameters |
| Mission problem → guidance | `PoweredDescentProblem` |
| Guidance → control | `GuidanceSolution`, holding a `Trajectory` exactly when solved |
| Truth → flight software | `TruthState` to `NavigationState`, through a navigation function |
| Control → plant | `ThrustCommand`, with a validity interval |
| Plant | `SimulationBackend`: `reset`, `advance`, `describe` |

- Guidance never sees a vehicle file, and prediction gravity is declared separately from the
  plant's. A test changes only the plant and requires a bit-identical plan.
- A `Trajectory` stores thrust acceleration at both ends of each segment, so held and linear
  controls, and jumps, share one exact interpolation rule. Extrapolation raises.
- The plant rejects commands outside their validity interval and enforces engine limits itself.
- An algorithm raises on a prediction model it does not know.

Expected to break: 6-DOF needs attitude in states and commands; rendezvous needs another problem
type. Extract a common base then, with two examples in hand.
