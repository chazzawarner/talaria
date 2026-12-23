# First vertical slice: Mars powered descent

## Mathematical scope
Use a synthetic lander, local Cartesian ENU frame, flat stationary surface, constant gravity g=(0,0,-3.711) m/s², no atmosphere, no rotation, ideal continuously steerable thrust. State x=(r,v,m); control T in newtons.

r_dot=v; v_dot=g+T/m; m_dot=-||T||/(Isp*g0), g0=9.80665 m/s².
Minimise propellant (maximise final mass), with initial state fixed, terminal r=v=0, dry mass floor, thrust bounds, glide slope ||r_xy|| <= r_z tan(theta), optional speed and thrust pointing constraints. Start with fixed final time; search feasible final times externally later. Landing is terminal state attainment, not contact simulation.

## Convexification
Read Açıkmeşe & Ploen and the published G-FOLD formulation before implementing. Introduce z=ln(m/m_ref), u=T/m, sigma relaxed acceleration magnitude, alpha=1/(Isp*g0). Then r_dot=v, v_dot=g+u, z_dot=-alpha*sigma, ||u||<=sigma. Objective maximise z_final. Physical thrust bounds become Tmin/m <= sigma <= Tmax/m in the relaxed problem; the lower/upper exponential bounds need the paper's appropriate convex treatment or conservative approximations with documented domains. Do not feed nonconvex constraints to a conic solver or claim arbitrary approximations are lossless. Check relaxation tightness sigma-||u||, reconstruct thrust, independently propagate physical mass and verify continuous-time constraints. If the initial implementation uses a simplified convex formulation, label it honestly as a PDG baseline, not verified G-FOLD.

Use CVXPY + Clarabel first, explicit nondimensionalisation, fixed-step transcription with documented control interpolation and derivative/integration checks. Consider exact ZOH discretisation for linear transformed dynamics; refine grid and compare. Later implement a standalone Rust package using Clarabel.rs if warranted. Compare against published or upstream reference cases, and a nonlinear direct transcription if feasible.

## Synthetic craft and scenario (proposed YAML, SI)
```yaml
vehicle:
  id: mars_demo_v1
  dry_mass_kg: 1000
  initial_propellant_kg: 800
  actuators:
    - id: ideal_engine
      type: ideal_thrust_vector
      min_thrust_n: 1000
      max_thrust_n: 22000
      isp_s: 300
  fidelity: point_mass
scenario:
  frame: mars_local_enu
  gravity_m_s2: [0, 0, -3.711]
  initial_position_m: [300, -150, 1500]
  initial_velocity_m_s: [-10, 5, -65]
  target_position_m: [0, 0, 0]
  target_velocity_m_s: [0, 0, 0]
  glide_slope_half_angle_deg: 45
  final_time_s: 50
  nodes: 101
  seed: 42
```
These are fictional starting parameters, not a published benchmark or confirmed feasible solution. Verify feasibility and document any adjustments. Define mass reference, angle conventions, actuator direction and terminal event explicitly.

## Experiments
1. Standalone solve with no simulator imports. Save trajectory, status, iterations, objective, residuals, solve wall time and relaxation gap.
2. Independent truth integration using scipy solve_ivp with physical thrust reconstruction, not the optimiser's discretisation. Compare terminal errors, fuel, path constraints and mesh refinement. Stop on ground crossing; do not hide premature impact.
3. Closed loop: ideal navigation then noisy estimates; replan at configurable cadence, track trajectory, handle saturation and failed solves. Never apply invalid or expired commands. Define a simulation-only safe termination policy before testing faults.
4. Add a simple independent baseline (e.g. polynomial guidance or direct NLP), same craft and scenario, compare fuel and feasibility. Do not claim optimality from solver status alone.
5. Disperse initial state, mass, thrust scale and gravity with documented synthetic distributions; report success fraction, terminal errors, fuel and solve time quantiles, failures and seed.

## Initial acceptance gates (proposed engineering targets, not achieved results)
- Nominal independent propagation terminal position error <= 1 m, speed <= 0.5 m/s, no dry-mass violation, thrust and glide slope within declared numerical tolerances; report between-node checks and refine if needed.
- Analytic free fall and constant-thrust test cases pass with tolerances justified by integrator accuracy; verify mass depletion and units.
- Report max relaxation gap and primal residuals; require documented thresholds and explain any non-tight relaxation.
- Infeasible cases return structured failure; no stale trajectory applied silently.
- Same vehicle runs with two guidance implementations without edits; guidance package imports no backend; deterministic seeded experiment replay within documented numerical tolerance.
- No claims of flight readiness or Mars mission fidelity.
