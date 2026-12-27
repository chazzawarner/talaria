# Make Your Own

A new craft, a new scenario, and a new algorithm to fly them, by hand and from nothing. The finished files are in
[`examples/`](../examples), and a test flies them. Set up as in the [quick start](../README.md#quick-start), and run
everything from the top of the repository.

## 1. A craft

`examples/small_lander.yaml`:

```yaml
schema: talaria.vehicle/1
id: small_lander
fidelity: point_mass
dry_mass_kg: 400
initial_propellant_kg: 200
engine:
  type: ideal_thrust_vector
  min_thrust_n: 500
  max_thrust_n: 6000
  isp_s: 290
visual: {body_radius_m: 0.9, body_height_m: 1.2}
sources: {dry_mass_kg: chosen, initial_propellant_kg: chosen, engine: chosen, visual: chosen}
```

Check that it can hover: full it weighs 600 kg × 3.711 m/s² = 2227 N on Mars, well under 6000 N. `sources` says that
we made these numbers up. For a real craft, say where each was published.

## 2. A scenario

`examples/crater_descent.yaml`:

```yaml
schema: talaria.scenario/1
name: crater_descent
description: A small lander comes down into a crater from 600 m.
frame: mars_local_enu
vehicle: small_lander.yaml
initial: {position_m: [120, 60, 600], velocity_m_s: [-4, 0, -30]}
target: {position_m: [0, 0, 0], velocity_m_s: [0, 0, 0]}
constraints: {glide_slope_half_angle_deg: 60}
final_time: {fixed_s: 30}
guidance:
  algorithm: least_effort
  config: {segments: 60}
  gravity_m_s2: [0, 0, -3.711]
truth: {gravity_m_s2: [0, 0, -3.711]}
```

Positions are east, north and up from the target, in metres. [Input fields](scenario-fields.md) has the rest.

`least_effort` does not exist yet, so try the file with an algorithm that does:

```sh
uv run talaria run examples/crater_descent.yaml --guidance gfold
```

Every line should say `pass`, and the last ones `PASS` and where the run was saved. If the file has a mistake, the error
names the field.

## 3. An algorithm

An algorithm is a small Python package. This one finds the gentlest acceleration that arrives on time.

If each segment lasts $`h`$ and holds acceleration $`a_k`$, the end depends on the $`a_k`$ in a straight-line way:

```math
v_f = v_0 + \sum_k h\, a_k, \qquad
r_f = r_0 + v_0 t_f + \sum_k h \left(t_f - t_k - \tfrac{h}{2}\right) a_k
```

That is two equations for each axis and many unknowns. Least squares gives the smallest answer. Thrust is then
$`a_k - g`$, for each kilogram.

`examples/least_effort/src/least_effort/__init__.py`:

```python
class LeastEffort:
    def __init__(self, segments: int = 50):  # `guidance.config` in a scenario fills these in
        self.segments = segments

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        started = time.perf_counter()
        start, gravity = problem.initial, problem.prediction.gravity_m_s2
        t = np.linspace(0, problem.final_time_s, self.segments + 1)
        h = t[1]

        # What one m/s² during each segment adds to the final velocity, and to the final position.
        effect = np.stack([np.full(self.segments, h), h * (t[-1] - t[:-1] - h / 2)])
        needed = np.stack(
            [
                problem.target_velocity_m_s - start.velocity_m_s,
                problem.target_position_m - start.position_m - start.velocity_m_s * t[-1],
            ]
        )
        # Of the many accelerations that arrive, this returns the smallest.
        acceleration = np.linalg.lstsq(effect, needed)[0]

        origin = np.zeros((1, 3))
        velocity = start.velocity_m_s + np.vstack([origin, np.cumsum(h * acceleration, axis=0)])
        step = h * (velocity[:-1] + velocity[1:]) / 2
        position = start.position_m + np.vstack([origin, np.cumsum(step, axis=0)])
        thrust = acceleration - gravity
        delta_v = np.append(0, np.cumsum(h * np.linalg.norm(thrust, axis=1)))
        mass = start.mass_kg * np.exp(-delta_v * problem.capability.mass_flow_per_newton)

        trajectory = Trajectory(
            epoch_ns=start.time_ns,
            time_s=t,
            position_m=position,
            velocity_m_s=velocity,
            mass_kg=mass,
            thrust_accel_start=thrust,  # the same at both ends of a segment: held steady
            thrust_accel_end=thrust,
            gravity_m_s2=gravity,
        )
        diagnostics = SolverDiagnostics("numpy", solve_time_s=time.perf_counter() - started)
        return GuidanceSolution(GuidanceStatus.SOLVED, diagnostics, trajectory)
```

The file's imports are all from `numpy`, `time` and `talaria_contracts`. Beside it, `examples/least_effort/pyproject.toml`
gives Talaria its name:

```toml
[project]
name = "least-effort"
version = "0.1.0"
description = "Example guidance for Talaria: the gentlest thrust that arrives."
requires-python = ">=3.13"
dependencies = ["talaria-contracts", "numpy>=2"]

[project.entry-points."talaria.guidance"]
least_effort = "least_effort:LeastEffort"

[tool.uv.sources]
talaria-contracts = { path = "../../packages/contracts", editable = true }

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

Ask Talaria whether it keeps to the interface, before flying anything:

```sh
uv run --with-editable examples/least_effort talaria verify --plugin least_effort --config '{segments: 60}'
```

It ends with `ACCEPTED with warnings`. The warning is that `least_effort` says "solved" even where nothing could be. Any `fail` says what to
mend. [Verification](verification.md#now-accepting-a-plugin) explains each line.

## 4. Fly it

`--with-editable` adds your package without changing Talaria. Edits to it take effect at the next run.

```sh
uv run --with-editable examples/least_effort talaria run examples/crater_descent.yaml
uv run --with-editable examples/least_effort talaria verify examples/crater_descent.yaml
```

This algorithm knows nothing of the glide slope or the engine. Start it lower and faster, at `[500, 0, 300]` say, and its plan
leaves the cone. The run then ends with `FAIL  plan: outside glide slope`, and nothing is flown. That is the point of the checks:
you can try an unfinished idea and trust the verdict.

To compare it with others, use `--guidance gfold` or `--guidance polynomial` on the same scenario.

To choose it from the app as well, install it: `uv pip install -e examples/least_effort`.

## 5. Find out how often it works

`examples/crater_campaign.yaml`:

```yaml
schema: talaria.campaign/1
name: crater_campaign
scenario: crater_descent.yaml
runs: 100
vary:
  scenario.initial.position_m.0: {normal: 20}
  scenario.initial.position_m.1: {normal: 20}
  scenario.truth.thrust_scale: {uniform: 0.03}
```

```sh
uv run --with-editable examples/least_effort talaria campaign examples/crater_campaign.yaml
```

It prints the pass rate with its 95% interval, every cause of failure, and how big the landing zone is. Here all 100 land
within a millimetre, because navigation is perfect. Add a `navigation` group, as in
[mars_descent_noisy](../scenarios/mars_descent_noisy.yaml), to see a real spread.

## 6. See it

Copy your craft and scenario into `assets/vehicles/` and `scenarios/`, with the `vehicle` path changed to match, and they
appear under New Run in the app. Runs and campaigns made on the command line appear by themselves.

## Before you trust it

A pass means this flight kept these limits. To believe the algorithm, compare its answers with something you did not write: a
published case, or another solver. [Verification](verification.md) says how the built-in ones were tested.
