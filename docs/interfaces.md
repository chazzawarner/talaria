# Interfaces

What each part of Talaria gives the next, for anyone adding a scenario, a craft or an algorithm. To be
led through it with working files, read [Make your own](make-your-own.md) first.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/interfaces-dark.svg">
  <img src="images/interfaces-light.svg" alt="Scenario, vehicle and campaign files go into lab, which gives guidance a problem and gets a plan, gives physics commands and gets the state, and writes a record that the app, replay, verify and export read">
</picture>

| You want to | Write | Read |
|---|---|---|
| Fly something new | A scenario, in YAML | [Scenario](#scenario) |
| Fly another craft | A vehicle, in YAML | [Craft](#craft) |
| Know how often it works | A campaign, in YAML | [Campaign](#campaign) |
| Try your own algorithm | A Python class with one method | [Guidance](#guidance) |
| Swap the simulator | A Python class with three methods | [Physics](#physics) |
| Pose another kind of problem | One Python file | [Problem](#problem) |
| Use the results elsewhere | Nothing: read JSON or CSV | [Record](#record) |

## Rules everywhere

- **Units are SI** and written in the name: `thrust_n`, `gravity_m_s2`. Degrees appear only where a name says `_deg`.
- **Time** is a whole number of nanoseconds from the start of the run. Inside a plan it is seconds from the plan's own start.
- **Frames** are named, and defined in [Frames](frames.md). Each problem uses one, and refuses others.
- **Quaternions** put the scalar first and take body axes to world axes.
- **Unknown fields are errors.** A misspelt setting stops the run instead of being ignored.
- **Nothing is extrapolated.** Asking a plan for a time outside itself is an error.

## Scenario

One YAML file says what is asked. Its `schema` picks the problem:

| `schema` | Problem | `frame` | Shortest example |
|---|---|---|---|
| `talaria.scenario/1` | Powered descent of a point mass | `mars_local_enu` | [mars_descent](../scenarios/mars_descent.yaml) |
| `talaria.attitude_landing/1` | Landing with attitude | `mars_local_enu` | [szmuk2018_in_plane](../scenarios/szmuk2018_in_plane.yaml) |
| `talaria.touchdown/1` | The last metres, on legs | `mars_local_enu` | [mars_touchdown](../scenarios/mars_touchdown.yaml) |
| `talaria.docking/1` | Docking of two free craft | `target_start_inertial` | [docking](../scenarios/docking.yaml) |
| `talaria.rendezvous/1` | Meeting a target in orbit | `LVLH_ROTATING` | [carter1991_case1](../scenarios/carter1991_case1.yaml) |
| `talaria.lunar_landing/1` | Orbit to rest on the Moon | `moon_site_enu` | [blue_ghost_m1](../scenarios/blue_ghost_m1.yaml) |
| `talaria.orbital_docking/1` | Hold to hooks closed, in orbit | `LVLH_ROTATING` | [crew_dragon_demo2](../scenarios/crew_dragon_demo2.yaml) |
| `talaria.tower_catch/1` | Belly fall to rest on a tower's arms | `earth_site_enu` | [starship_flight15](../scenarios/starship_flight15.yaml) |
| `talaria.orbital_refuelling/1` | Docking, then propellant moved across | `LVLH_ROTATING` | [starship_refuelling](../scenarios/starship_refuelling.yaml) |
| `talaria.orbital_capture/1` | Arms catch a tumbling craft | `LVLH_ROTATING` | [clearspace_1_proba_1](../scenarios/clearspace_1_proba_1.yaml) |
| `talaria.sky_crane/1` | A rover lowered on ropes from a hovering stage | `mars_local_enu` | [perseverance](../scenarios/perseverance.yaml) |

[Input fields](scenario-fields.md) lists every field of each. Most have the same groups:

| Group | Holds |
|---|---|
| `initial`, `target` or `final` | Where it starts and where it should end |
| `constraints` or `limits` | What the path must obey |
| `guidance` | Which algorithm, its options, and the gravity it **believes** |
| `truth` | What is **really** so: gravity, engine strength, time step. Guidance is never told |
| `gates` | What counts as success |

These fields are common to every file:

- `name`: small letters, digits and `_`. It names the run's folder.
- `description`: one sentence, shown in the app.
- `sources`: where numbers came from. Each entry is `published`, `measured`, `inferred` or `chosen`, then an optional
  `: reason`. A path covers everything beneath it, and the longest one wins. Runs ignore it.

```yaml
sources:
  engine: "published: Blackmore et al. 2010, Eq. 72"
  engine.isp_s: "inferred: 225 s times cos 27 degrees"
  visual: chosen
```

`talaria validate FILE` checks a file without flying it. `talaria describe FILE` prints the problem's equations with
the file's numbers.

## Craft

For powered descent the craft is its own file, `talaria.vehicle/1`, so one craft can fly many scenarios. The
scenario's `vehicle` is a path to it, relative to the scenario. In every other problem the craft is a group in the scenario:
`lander`, or `chaser` and `target`.

What a craft must state depends on what the problem can use:

| Problem | Mass | Shape | Engine |
|---|---|---|---|
| Powered descent | Dry, propellant | Only to draw it | Any direction at once, between least and most thrust |
| Landing with attitude | and inertia | Only to draw it | One on a gimbal, below the centre of mass |
| Touchdown | All of it, inertia | Body, legs and feet; they touch the ground | One with a lag, and torque about each axis |
| Docking | Each craft's, inertia | Port and capture ring; they touch | Force and torque about each axis |
| Rendezvous | None: a point | None | Instant changes of velocity |
| Lunar landing | Dry, starting, inertia | Legs that crush | One steady, a ring of pulsed ones |

`visual` is for drawing only. A craft without a size is shown as a dot, never at a guessed size.

## Guidance

Guidance is a class with one method, `solve`. It takes a problem and returns an answer. All the types are in
[`talaria_contracts`](../packages/contracts/src/talaria_contracts), which needs only numpy.

```python
class GuidanceAlgorithm(Protocol):
    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution: ...
```

There are three kinds, each with its own entry-point group:

| Group | Takes | Returns | Built in |
|---|---|---|---|
| `talaria.guidance` | `PoweredDescentProblem` | `GuidanceSolution` with a `Trajectory` | `gfold`, `polynomial` |
| `talaria.attitude_guidance` | `AttitudeDescentProblem` | `AttitudeSolution` with a `RigidTrajectory` | `scvx` |
| `talaria.impulsive_guidance` | `RendezvousProblem` | `RendezvousSolution` with an `ImpulsePlan` | `hcw` |

Touchdown and docking fly a fixed controller. The Moon landing uses its own law, `dsouza`. None of the three takes a plugin yet.

### What it is given

For powered descent:

| `problem.` | Meaning |
|---|---|
| `initial` | `position_m`, `velocity_m_s`, `mass_kg` and `time_ns`, as navigation believes them |
| `target_position_m`, `target_velocity_m_s` | Where to arrive, and how fast |
| `final_time_s` | How long to take, exactly |
| `capability` | `dry_mass_kg`, `min_thrust_n`, `max_thrust_n`, `isp_s`, with any reserve already taken off |
| `prediction.gravity_m_s2` | The gravity to plan with |
| `constraints` | `glide_slope_half_angle_deg`, `max_speed_m_s`, `max_tilt_deg`. `None` means no limit |

If the scenario asks for the best flight time, `solve` is called many times. It must not remember anything between calls.

### What it returns

A `status`, `diagnostics`, and a `trajectory` exactly when the status is `SOLVED`.

| `Trajectory` | Shape | Rule |
|---|---|---|
| `epoch_ns` | | The problem's `initial.time_ns` |
| `time_s` | K+1 | From 0, increasing, ending at `final_time_s` |
| `position_m`, `velocity_m_s` | K+1 × 3 | Must follow exactly from the accelerations: r″ = g + a |
| `mass_kg` | K+1 | Falls by $`\lVert T \rVert / (I_{sp} g_0)`$ |
| `thrust_accel_start`, `thrust_accel_end` | K × 3 | Thrust over mass at each end of a segment, straight-line between. Equal ends hold it steady |
| `gravity_m_s2` | 3 | The problem's |

If there is no answer, say why: `INFEASIBLE`, `CONSTRAINT_VIOLATION`, `TIME_LIMIT` or `NUMERICAL_FAILURE`, with a
`diagnostics.message`. `INFEASIBLE` may come with an `InfeasibilityProof`, which Talaria checks.

### What happens to it

1. Every limit is worked out again, at the plan's points and between them. **A plan that breaks one is not flown**, whatever its status.
2. The plan is flown through separate equations, and must arrive.
3. A tracker follows it in Basilisk, with gravity and an engine that may not be what guidance was told.

So an algorithm need not check itself, and cannot pass by claiming to have solved the problem.

### Changing the plan in flight

When to plan again is the algorithm's choice, not the scenario's. One that wants to adds a second method:

```python
class InFlightGuidance(GuidanceAlgorithm, Protocol):
    def update(
        self, problem: PoweredDescentProblem, plan: Trajectory
    ) -> GuidanceSolution | None: ...
```

Talaria calls `update` once every control period. `problem` is as it now stands, from where navigation says the craft is, with
the time left on `plan`, the one being flown. Return `None` to carry on, or a solution with a new plan:

- Its `epoch_ns` says when it takes over: now, or later to leave time to work it out. It must be before `plan` ends.
- It may last as long as it likes, so the landing time can change.
- It should start where the craft will be then. Talaria does not predict that for you.
- Until it starts, a newer plan replaces it.

Talaria checks every new plan as strictly as the first. One that fails, starts in the past or never comes changes nothing: the craft
goes on with the plan it has. The record holds each plan and what became of it. A new object is made for each flight, so
`update` may keep notes, such as when it last planned.

The simulated flight does not wait for `update`. The record says how long each call really took (`took_s`), to compare with the
time the plan allowed itself.

| Built in | Plans again if `guidance.config` has | How |
|---|---|---|
| `gfold` | `replan_every_s` | From where the craft will be `replan_lead_s` later. Not in the last `replan_min_to_go_s` |
| `polynomial` | `replan_every_s` | From where the craft is now. Not in the last `replan_min_to_go_s` |

[mars_descent_replanned](../scenarios/mars_descent_replanned.yaml) shows it: the craft is pushed off every plan, and the plan moves to meet it.

### How it is found

By name, among installed packages:

```toml
[project.entry-points."talaria.guidance"]
least_effort = "least_effort:LeastEffort"
```

The scenario's `guidance.algorithm` is that name, and `guidance.config` becomes the class's keyword arguments. Guidance
must not import `talaria_lab` or a simulator. It would work, but then it could see the truth.

`talaria verify --plugin NAME` [checks all of this](verification.md#now-accepting-a-plugin), and so can a test of your own:

```python
from talaria_lab.acceptance import accept

assert accept("least_effort", {"segments": 60}).verdict == "accepted"
```

## Physics

Powered descent flies any `SimulationBackend`:

| Method | Does |
|---|---|
| `reset(state)` | Starts from a `TruthState` |
| `advance(command, until_ns)` | Applies one steady force up to `until_ns`, or to the first contact or empty tank. Returns the state, the force really applied, and what stopped it |
| `describe()` | Says what it is and assumes, for the record |

It must refuse a command outside its `valid_from_ns` to `expires_ns`. From Python, pass one as
`execute(scenario, vehicle, plant=...)`. Files can choose `basilisk` or `analytic` only. The other problems drive Basilisk directly.

## Campaign

`talaria.campaign/1` flies one scenario many times. `vary` maps a dotted path to a spread that is added to the file's number:

- Paths start at `scenario` or `vehicle`. A list's items are numbered from 0: `scenario.initial.position_m.2` is height.
- `{normal: 50}` is one standard deviation. `{uniform: 0.03}` is half the width.
- Any number in any problem can vary. If the scenario has `navigation`, each run gets its own errors.
- Run N depends only on `seed` and N. `talaria campaign FILE --only N` flies it alone, in full.
- With `required_pass_rate`, the campaign passes only if the **low end** of the 95% interval reaches it.

## Problem

A new kind of problem is one file in [`talaria_lab/problems`](../packages/lab/src/talaria_lab/problems) and a line in
its registry. [Rendezvous](../packages/lab/src/talaria_lab/problems/rendezvous.py) is a short one to copy. It ends with:

```python
PROBLEM = Problem("rendezvous", Scenario, execute, plot, ABOUT)
```

| Part | Is |
|---|---|
| `Scenario` | A `ScenarioBase` with the file's fields and their limits. Its `schema` is `talaria.<name>/1` |
| `execute(scenario)` | Plans, checks, flies, checks again, and returns a `Record` |
| `plot(record, path)` | Draws a summary picture |
| `ABOUT` | Its goal, equations and symbols, for `describe` and the app. Each `Equation` has a role in the standard form (`minimise`, `over`, `dynamics`, `limits`, `start`, `end`; or `control` and `succeeds`) and names the symbols it uses |

`run`, `replay`, `export`, `campaign`, `verify`, `describe` and the app then work on it. The app draws it in 3D only once
[`scene.ts`](../ui/src/scene.ts) knows how. [Verification](verification.md) says what a problem needs before its answers are believed.

## Record

A run is a folder in `runs/`:

| File | Holds |
|---|---|
| `run.json` | Everything: inputs, plan, checks, telemetry, outcome |
| `manifest.json` | When, which commit, which versions, and a hash of the telemetry |
| `plots.png` | A summary |
| `evidence.json` | What `talaria verify` found, if it was asked |

`run.json` for every problem has:

| Key | Holds |
|---|---|
| `schema` | `talaria.run/1` for powered descent, `talaria.record/1` for the rest |
| `scenario` | The file, with every default filled in |
| `outcome`, `passed` | One word for how it ended, and whether that and every check were good |
| `checks` | Each with `name`, `value`, `limit`, `unit`, `passed` |
| `guidance` | Algorithm, status, the plan as `reference`, and solver details |
| `backend` | The simulator, and what it assumes |
| `telemetry` | One list for each signal, all as long as `time_s`. Units are in the names |

Powered descent adds `vehicle`, and if guidance planned again, `plans` and `replans`: what it offered, when, and what became of it. The rest add `problem` and `results`, their headline numbers.

A campaign's folder has `campaign.json` (`talaria.campaign_record/1`), `runs.csv` with a row for each run, a manifest and a picture.
`campaign.json` holds the `campaign` and its `inputs`, the `nominal` run, every run in `runs`, quantiles over time in `bands`, and a
`summary`: pass rate, failures by cause, results with intervals, and the landing zone. `corridor` holds the tubes round the mean path.

`talaria export runs/* --out results.zip` turns runs into CSV and a report, with an
[`interchange.json`](record-interchange.md) that describes either kind of record in the same way.

**Not recorded:** the version of a guidance package that is not Talaria's own. Note it yourself if a result must be repeated.
