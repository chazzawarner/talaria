# Input Fields

Written by `docs/fields.py` from the code that checks these files. [Interfaces](interfaces.md) explains how they fit together, and the fields every file has: `schema`, `name`, `description`, `frame` and `sources`. Units are in the names: `_m_s2` is m/s², `_n_s_m` is N s/m.

"Needed" means the file is refused without it. A blank means it may be left out, and is then off, unlimited, or filled in from its own parts.

## Powered Descent: Scenario

`talaria.scenario/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `vehicle` | text | needed | Path relative to the scenario file. |
| `initial` | a group | needed | Where it starts, in the scenario's frame. |
| `initial.position_m` | 3 numbers | needed |  |
| `initial.velocity_m_s` | 3 numbers | needed |  |
| `target` | a group | needed | Where it should arrive, and how fast; usually zero. |
| `target.position_m` | 3 numbers | needed |  |
| `target.velocity_m_s` | 3 numbers | needed |  |
| `constraints` | a group |  | Limits on the path; one left out does not apply. |
| `constraints.glide_slope_half_angle_deg` | number > 0, < 90 |  | Stay inside a cone above the target, this far from vertical. |
| `constraints.max_speed_m_s` | number > 0 |  | In any direction. |
| `constraints.max_tilt_deg` | number > 0, ≤ 180 |  | Of the thrust, from straight up. |
| `final_time` | one of these | needed | One of the two. |
| `final_time.fixed_s` | number > 0 | needed | Arrive exactly this long after the start. |
| `final_time.search_s` | 2 numbers, each > 0 | needed | Look between these for the time that needs least propellant. |
| `guidance` | a group | needed | Who plans, and what they believe. |
| `guidance.algorithm` | text | needed | The name of an installed guidance algorithm. |
| `guidance.config` | a map | `{}` | Options for that algorithm, by name. |
| `guidance.gravity_m_s2` | 3 numbers | needed | What the prediction model believes, not what the plant does. |
| `guidance.thrust_reserve_fraction` | number ≥ 0, < 0.5 | `0.0` | Share of the engine's thrust range kept back from guidance at each end, for tracking. |
| `control` | a group |  | How the plan is followed. |
| `control.period_ms` | whole number > 0 | `20` | Time between commands. |
| `control.bandwidth_rad_s` | number ≥ 0 | `1.5` | How hard tracking corrects; 0 disables feedback. Sized for ideal navigation and instant thrust steering; attitude lag would forbid it. |
| `truth` | a group | needed | What guidance is not told. |
| `truth.backend` | `basilisk` or `analytic` | `basilisk` | Which simulation flies it. `analytic` is our own small plant, kept to cross-check Basilisk. |
| `truth.gravity_m_s2` | 3 numbers | needed | What really pulls; make it differ from guidance's to test robustness. |
| `truth.thrust_scale` | number > 0 | `1.0` | What the engine really gives, as a share of what is asked. |
| `gates` | a group |  | What counts as success. |
| `gates.terminal_position_m` | number > 0 | `1.0` | Largest miss that still passes. |
| `gates.terminal_speed_m_s` | number > 0 | `0.5` | Largest error in final velocity that still passes. |
| `navigation` | a group |  | How far flight software is from the truth. Left out, it knows the truth exactly. |
| `navigation.seed` | whole number ≥ 0 | `0` | The same seed gives the same errors. |
| `navigation.noise` | a group |  | Drawn afresh for every reading. One standard deviation along each axis, with a normal distribution. |
| `navigation.noise.position_m` | number ≥ 0 | `0.0` |  |
| `navigation.noise.velocity_m_s` | number ≥ 0 | `0.0` |  |
| `navigation.bias` | a group |  | Drawn once, and kept for the whole flight. One standard deviation along each axis, with a normal distribution. |
| `navigation.bias.position_m` | number ≥ 0 | `0.0` |  |
| `navigation.bias.velocity_m_s` | number ≥ 0 | `0.0` |  |
| `final_descent` | a group |  | Plan to a point above the target, then come straight down until the ground is met. |
| `final_descent.height_m` | number > 0 | needed | Of that point above the target. |
| `final_descent.speed_m_s` | number > 0 | needed | Downwards, from there to the ground. |

## Powered Descent: Vehicle

`talaria.vehicle/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `id` | text | needed | A name for it. |
| `fidelity` | `point_mass` | needed | Only its mass and engine matter: it has no attitude. |
| `dry_mass_kg` | number > 0 | needed |  |
| `initial_propellant_kg` | number > 0 | needed | On board at the start. |
| `engine` | a group | needed | One engine producing thrust in any direction instantly. Not a real engine. |
| `engine.type` | `ideal_thrust_vector` | needed |  |
| `engine.min_thrust_n` | number ≥ 0 | needed | It cannot burn below this, or be turned off. |
| `engine.max_thrust_n` | number > 0 | needed |  |
| `engine.isp_s` | number > 0 | needed | Specific impulse. |
| `visual` | a group |  | Drawing hints. Nothing in the dynamics reads these. |
| `visual.body_radius_m` | number > 0 | `1.5` |  |
| `visual.body_height_m` | number > 0 | `2.0` |  |

## Campaign

`talaria.campaign/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `scenario` | text | needed | Path relative to the campaign file. |
| `runs` | whole number ≥ 1, ≤ 100000 | needed | How many times to fly it. |
| `seed` | whole number ≥ 0 | `0` | The same seed gives the same runs. |
| `required_pass_rate` | number ≥ 0, < 1 |  | The campaign passes if the lower end of the interval on its pass rate is at least this. |
| `vary` | a group | needed | Dotted paths, such as scenario.initial.position_m.0 or vehicle.engine.isp_s. What is added to the value in the file: one of the two. |
| `vary.normal` | number > 0 |  | One standard deviation. |
| `vary.uniform` | number > 0 |  | Half the width. |

## Touchdown

`talaria.touchdown/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `lander` | a group | needed |  |
| `lander.mass_kg` | number > 0 | needed | All of it, feet included; propellant burnt in these seconds is ignored. |
| `lander.inertia_kg_m2` | 3 numbers, each > 0 | needed | Body axes, about the centre of mass. |
| `lander.centre_of_mass_height_m` | number > 0 | needed | Above the soles, legs unloaded. |
| `lander.body_radius_m` | number > 0 | needed |  |
| `lander.body_height_m` | number > 0 | needed |  |
| `lander.legs` | a group | needed | Four vertical struts, each a spring and damper, with a ball for a foot. |
| `lander.legs.footprint_radius_m` | number > 0 | needed | From the lander's axis to each foot. |
| `lander.legs.stiffness_n_m` | number > 0 | needed |  |
| `lander.legs.damping_n_s_m` | number ≥ 0 | needed |  |
| `lander.legs.travel_m` | number > 0 | needed | How far a leg can shorten. |
| `lander.legs.foot_mass_kg` | number > 0 | `10.0` |  |
| `lander.legs.foot_radius_m` | number > 0 | `0.15` |  |
| `lander.max_thrust_n` | number > 0 | needed |  |
| `lander.engine_lag_s` | number > 0 | needed | First-order. |
| `lander.max_torque_n_m` | number ≥ 0 | needed | About each axis, to hold attitude. |
| `ground` | a group |  |  |
| `ground.slope_deg` | number ≥ 0, < 60 | `0.0` | Falls away towards +x. |
| `ground.friction` | number > 0 | `0.8` |  |
| `initial` | a group | needed |  |
| `initial.clearance_m` | number ≥ 0 | needed | From the ground to the sole of a foot above the origin. |
| `initial.velocity_m_s` | 3 numbers | needed |  |
| `initial.tilt_deg` | number | `0.0` | About y, so positive leans towards +x. |
| `initial.heading_deg` | number | `45.0` | Turns the feet; at 45 two legs share the downhill side. |
| `control` | a group | needed |  |
| `control.period_ms` | whole number > 0 | `10` | Time between commands. |
| `control.descent_speed_m_s` | number > 0 | needed | Held until contact. |
| `control.speed_gain_per_s` | number > 0 | `2.0` | How hard it corrects its speed. |
| `control.attitude_bandwidth_rad_s` | number > 0 | `2.0` |  |
| `truth` | a group | needed |  |
| `truth.gravity_m_s2` | 3 numbers | needed |  |
| `truth.step_us` | whole number > 0, ≤ 5000 | `1000` | Of the simulation. |
| `truth.settle_s` | number > 0 | `10.0` | Flown on after first contact. |
| `truth.give_up_s` | number > 0 | `60.0` | Ends the run if nothing has touched. |
| `gates` | a group |  |  |
| `gates.rest_tilt_deg` | number > 0 | `10.0` | Most lean at rest, from the slope, that still passes. |

## Docking

`talaria.docking/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `chaser` | a group | needed |  |
| `chaser.mass_kg` | number > 0 | needed |  |
| `chaser.inertia_kg_m2` | 3 numbers, each > 0 | needed | About the centre of mass. |
| `chaser.port_m` | number > 0 | needed | From the centre of mass to the docking plane. |
| `chaser.visual` | a group | needed | The body as drawn: a cylinder along x, about the centre of mass. The dynamics ignore it. |
| `chaser.visual.body_radius_m` | number > 0 | needed |  |
| `chaser.visual.body_length_m` | number > 0 | needed |  |
| `chaser.max_force_n` | number > 0 | needed | Along each body axis. |
| `chaser.max_torque_n_m` | number > 0 | needed | About each. |
| `target` | a group | needed | Its long axis is x, and its docking port is on that axis. |
| `target.mass_kg` | number > 0 | needed |  |
| `target.inertia_kg_m2` | 3 numbers, each > 0 | needed | About the centre of mass. |
| `target.port_m` | number > 0 | needed | From the centre of mass to the docking plane. |
| `target.visual` | a group | needed | The body as drawn: a cylinder along x, about the centre of mass. The dynamics ignore it. |
| `target.visual.body_radius_m` | number > 0 | needed |  |
| `target.visual.body_length_m` | number > 0 | needed |  |
| `mechanism` | a group | needed | The capture ring, on the chaser. It slides along the docking axis. |
| `mechanism.ring_radius_m` | number > 0 | `0.6` |  |
| `mechanism.ring_mass_kg` | number > 0 | `50.0` |  |
| `mechanism.stiffness_n_m` | number > 0 | needed |  |
| `mechanism.damping_n_s_m` | number ≥ 0 | needed |  |
| `mechanism.travel_m` | number > 0 | needed | How far the ring can be pushed back. |
| `capture_limits` | a group |  | Capture happens inside these. Defaults: IDSS Interface Definition Document, revision F, table 3.3.1.1-2. |
| `capture_limits.closing_m_s` | 2 numbers, each > 0, ≥ 0 | `[0.05, 0.1]` | Least and most speed along the docking axis. |
| `capture_limits.lateral_m_s` | number > 0 | `0.04` | Across it. |
| `capture_limits.pitch_yaw_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.roll_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.lateral_m` | number > 0 | `0.1` | Most the ports may be off centre. |
| `capture_limits.pitch_yaw_deg` | number > 0 | `4.0` |  |
| `capture_limits.roll_deg` | number > 0 | `4.0` |  |
| `initial` | a group | needed |  |
| `initial.range_m` | number > 0 | needed | Between the docking planes, ring extended. |
| `initial.lateral_m` | 2 numbers | `[0.0, 0.0]` | How far off the docking axis, along y and z. |
| `initial.chaser_tilt_deg` | 3 numbers | `[0.0, 0.0, 0.0]` | Rotation vector. |
| `initial.target_rate_deg_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `control` | a group | needed |  |
| `control.period_ms` | whole number > 0 | `100` | Time between commands. |
| `control.contact_speed_m_s` | number > 0 | needed | To touch at. |
| `control.far_speed_m_s` | number > 0 | `0.3` | Most, further away. |
| `control.bandwidth_rad_s` | number > 0 | `0.3` |  |
| `control.aim_error_m` | 2 numbers | `[0.0, 0.0]` | What a real sensor would get wrong: where the port is, and which way it faces. |
| `control.aim_error_deg` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `control.corridor` | a group |  | A cone that opens from the target's port, about its docking axis. The chaser closes in only while the middle of its ring is inside, and holds its distance otherwise. |
| `control.corridor.radius_m` | number > 0 | `0.05` | At the port. |
| `control.corridor.slope` | number ≥ 0 | `0.1` | Metres wider for each metre away. |
| `control.corridor.lean_deg` | number > 0 | `3.0` | Most it may be turned from the target and still close in. |
| `truth` | a group |  |  |
| `truth.step_us` | whole number > 0, ≤ 10000 | `5000` | Of the simulation. |
| `truth.settle_s` | number > 0 | `60.0` | Flown on after first contact. |
| `truth.give_up_s` | number > 0 | `300.0` | Ends the run if they have not touched. |

## Attitude Landing

`talaria.attitude_landing/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `lander` | a group | needed |  |
| `lander.dry_mass_kg` | number > 0 | needed |  |
| `lander.propellant_kg` | number > 0 | needed |  |
| `lander.inertia_kg_m2` | 3 numbers, each > 0 | needed | Body axes; constant. |
| `lander.engine` | a group | needed | One engine on a gimbal. It throttles and swings instantly. |
| `lander.engine.min_thrust_n` | number > 0 | needed |  |
| `lander.engine.max_thrust_n` | number > 0 | needed |  |
| `lander.engine.isp_s` | number > 0 | needed |  |
| `lander.engine.max_gimbal_deg` | number > 0, < 90 | needed | How far it swings from the body's axis. |
| `lander.engine.below_centre_m` | number > 0 | needed | From the centre of mass down to where the thrust acts. |
| `lander.visual` | a group | needed | The body as drawn. The dynamics ignore it. |
| `lander.visual.body_radius_m` | number > 0 | needed |  |
| `lander.visual.body_height_m` | number > 0 | needed |  |
| `limits` | a group |  |  |
| `limits.glide_slope_half_angle_deg` | number > 0, < 90 |  | Stay inside a cone above the target, this far from vertical. |
| `limits.max_tilt_deg` | number > 0, < 180 |  | Of the body, from upright. |
| `limits.max_rate_deg_s` | number > 0 |  | Fastest it may turn. |
| `initial` | a group | needed |  |
| `initial.position_m` | 3 numbers | needed |  |
| `initial.velocity_m_s` | 3 numbers | needed |  |
| `initial.attitude_deg` | 3 numbers |  | Rotation vector; left out, guidance chooses it. |
| `initial.rate_deg_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `target` | a group |  |  |
| `target.position_m` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `target.velocity_m_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `guidance` | a group | needed |  |
| `guidance.algorithm` | text | `scvx` | The name of an installed algorithm. |
| `guidance.config` | a map | `{}` | Options for that algorithm, by name. |
| `guidance.gravity_m_s2` | 3 numbers | needed | What guidance believes, not what the plant does. |
| `truth` | a group | needed |  |
| `truth.gravity_m_s2` | 3 numbers | needed |  |
| `truth.thrust_scale` | number > 0 | `1.0` | What the engine really gives, as a share of what is asked. |
| `truth.step_ms` | whole number > 0, ≤ 100 | `1` | Of the simulation. |
| `gates` | a group |  |  |
| `gates.position_m` | number > 0 | `0.1` |  |
| `gates.speed_m_s` | number > 0 | `0.1` |  |
| `gates.tilt_deg` | number > 0 | `0.5` |  |
| `gates.rate_deg_s` | number > 0 | `0.5` |  |

## Rendezvous

`talaria.rendezvous/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `orbit` | a group | needed | The target's: a circle in the X-Y plane of ICRF, starting on +X and heading for +Y. |
| `orbit.center_name` | `EARTH` | needed |  |
| `orbit.mu_m3_s2` | number > 0 | needed | The planet's gravitational parameter. |
| `orbit.radius_m` | number > 0 | needed |  |
| `initial` | a group | needed |  |
| `initial.position_m` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `initial.velocity_m_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `final` | a group |  |  |
| `final.position_m` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `final.velocity_m_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `duration_orbits` | number > 0, ≤ 100 | needed | Time allowed, in turns of the target's orbit. |
| `guidance` | a group |  |  |
| `guidance.algorithm` | text | `hcw` | The name of an installed algorithm. |
| `guidance.config` | a map | `{}` | Options for that algorithm, by name. |
| `truth` | a group |  |  |
| `truth.burn_scale` | number > 0 | `1.0` | What each burn really gives, as a share of what is asked. |
| `truth.step_ms` | whole number > 0, ≤ 10000 | `1000` | Of the simulation. |
| `gates` | a group | needed |  |
| `gates.position_m` | number > 0 | needed |  |
| `gates.speed_m_s` | number > 0 | needed |  |

## Lunar Landing

`talaria.lunar_landing/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `place` | a group | needed |  |
| `place.name` | text | needed |  |
| `place.latitude_deg` | number ≥ -90, ≤ 90 | needed |  |
| `place.longitude_deg` | number | needed |  |
| `place.radius_m` | number > 0 | needed | Of the ground there, from the Moon's centre. |
| `place.mu_m3_s2` | number > 0 | needed | The Moon's gravitational parameter. |
| `ground` | a group | needed | A plane through the target, fitted to measured terrain. |
| `ground.rises_east` | number | needed | Metres up for each metre east. |
| `ground.rises_north` | number | needed | The same, north. |
| `ground.friction` | number > 0 | needed |  |
| `lander` | a group | needed |  |
| `lander.dry_mass_kg` | number > 0 | needed |  |
| `lander.inertia_kg_m2` | 3 numbers, each > 0 | needed | Held constant as propellant burns. |
| `lander.centre_of_mass_height_m` | number > 0 | needed | Above the soles. |
| `lander.main` | a group | needed |  |
| `lander.main.thrust_n` | number > 0 | needed |  |
| `lander.main.isp_s` | number > 0 | needed |  |
| `lander.rcs` | a group | needed | Fixed engines that push straight up the body, each fully on or off. |
| `lander.rcs.thrust_n` | number > 0 | needed |  |
| `lander.rcs.isp_s` | number > 0 | needed |  |
| `lander.rcs.positions_m` | list of 2 numbers | needed | Body x and y. |
| `lander.rcs.window_ms` | whole number > 0 | needed | Each fires at most once in this long. |
| `lander.rcs.tick_ms` | whole number > 0 | needed | And for a whole number of these. |
| `lander.yaw_torque_n_m` | number > 0 | needed | Cold gas, taken as smooth. |
| `lander.legs` | a group | needed | Rigid tripods. Below each, a piston on a ball-jointed pad slides up the strut's own line, crushing honeycomb: a steady force, and it stays crushed. |
| `lander.legs.pad_offset_m` | number > 0 | needed | From the axis to each pad's ball joint, along x and along y. |
| `lander.legs.joint_height_m` | number > 0 | needed | Of the ball joint above the sole. |
| `lander.legs.pad_radius_m` | number > 0 | needed |  |
| `lander.legs.strut_top_m` | 2 numbers, each > 0 | needed | Offset along x and y, and height above the soles. |
| `lander.legs.crush_force_n` | number > 0 | needed | Along the strut. |
| `lander.legs.travel_m` | number > 0 | needed | How far it can crush. |
| `lander.legs.piston_mass_kg` | number > 0 | needed |  |
| `lander.legs.pad_mass_kg` | number > 0 | needed |  |
| `lander.visual` | `blue_ghost` |  | Which model a viewer may draw. |
| `initial` | a group | needed | Over the ground track; it begins pointing its engines straight along the flight. |
| `initial.downrange_m` | number > 0 | needed | West of the target, along the surface. |
| `initial.altitude_m` | number > 0 | needed | Of the soles. |
| `initial.speed_m_s` | number > 0 | needed | Over the ground, level and eastwards. |
| `initial.mass_kg` | number > 0 | needed | Propellant included. |
| `flight` | a group | needed |  |
| `flight.law` | `dsouza_1997` | `dsouza_1997` |  |
| `flight.phases[]` | a list | needed | Fly to a place and velocity by D'Souza's law, in a set time or the one that costs least. |
| `flight.phases[].name` | text | needed |  |
| `flight.phases[].main_engine` | true or false | needed | Whether it burns as well as the small ones. |
| `flight.phases[].target_m` | 3 numbers | needed | East and north over the ground, and the height of the soles. |
| `flight.phases[].velocity_m_s` | 3 numbers | needed |  |
| `flight.phases[].duration_s` | number > 0 |  | How long to take; give this or the next. |
| `flight.phases[].time_weight_m2_s4` | number > 0 |  | Price of time against effort, which then sets how long. |
| `flight.phases[].retargets[]` | a list | `[]` | A hazard seen: from this height down, aim somewhere else. |
| `flight.phases[].retargets[].altitude_m` | number > 0 | needed |  |
| `flight.phases[].retargets[].target_m` | 2 numbers | needed | East and north. |
| `flight.landing` | a group | needed |  |
| `flight.landing.descent_speed_m_s` | number > 0 | needed |  |
| `flight.landing.slow_from_m` | number > 0 | needed | Height of the soles; from here the speed falls in step with height. |
| `flight.landing.touchdown_speed_m_s` | number > 0 | needed | What it would reach at the ground. |
| `flight.landing.speed_gain_per_s` | number > 0 | needed |  |
| `flight.landing.position_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.landing.max_lean_deg` | number > 0 | needed | To steer sideways. |
| `flight.landing.weight_held` | number ≥ 0, < 1 | needed | Share, from then until engines off. |
| `flight.landing.feet_to_stop` | whole number ≥ 1, ≤ 4 | needed | How many must touch before the engines stop. |
| `flight.landing.confirm_s` | number ≥ 0 | needed | From when that many have touched to engines off. |
| `flight.commit_s` | number > 0 | `2.0` | The law divides by the time to go. This close to the end its last answer is flown out. |
| `flight.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.max_turn_rate_deg_s` | number > 0 | needed |  |
| `truth` | a group |  |  |
| `truth.substeps` | whole number ≥ 1 | `1` | Per engine tick, in flight. |
| `truth.contact_step_us` | whole number > 0, ≤ 5000 | `1000` | Of the simulation, once the legs are in it. |
| `truth.contact_from_m` | number > 0 | `2.0` | Height of the soles where the legs come into the model. |
| `truth.settle_s` | number > 0 | `8.0` | Flown on after the engines stop. |
| `truth.give_up_s` | number > 0 | `1000.0` | Ends the run if it has not landed. |
| `gates` | a group | needed |  |
| `gates.sink_rate_m_s` | number > 0 | needed | Fastest first touch, downwards. |
| `gates.drift_m_s` | number > 0 | needed | And sideways. |
| `gates.miss_m` | number > 0 | needed | From the last place it aimed for. |
| `gates.rest_tilt_deg` | number > 0 | needed | Most lean at rest. |
| `gates.altitude_rms_m` | number > 0 | needed | Against the reference. |
| `gates.last_half_metre_s` | number > 0 | needed | Difference from the reference in the time it takes. |
| `reference` | a group |  | Height by the real lander's altimeter against time before its touchdown signal. |
| `reference.source` | text | needed |  |
| `reference.sensor_height_m` | number | needed | Reading when standing on the ground. |
| `reference.altitude` | list of 2 numbers | needed |  |

## Orbital Docking

`talaria.orbital_docking/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `orbit` | a group | needed | A circle, about a planet that is a point mass. |
| `orbit.mu_m3_s2` | number > 0 | needed |  |
| `orbit.radius_m` | number > 0 | needed |  |
| `chaser` | a group | needed | Its nose, and its docking axis, point along x. |
| `chaser.visual` | `crew_dragon` or `orion` |  | How to draw it; the dynamics ignore it. |
| `chaser.mass_kg` | number > 0 | needed |  |
| `chaser.inertia_kg_m2` | 3 numbers, each > 0 | needed |  |
| `chaser.port_m` | number > 0 | needed | From the centre of mass forward to the docking plane. |
| `chaser.thrusters` | a group | needed | All of one kind. |
| `chaser.thrusters.thrust_n` | number > 0 | needed |  |
| `chaser.thrusters.isp_s` | number > 0 | needed |  |
| `chaser.thrusters.window_ms` | whole number > 0 | needed | Each fires at most once in this long. |
| `chaser.thrusters.tick_ms` | whole number > 0 | needed | And for a whole number of these: its shortest pulse. |
| `chaser.thrusters.layout[]` | a list | needed |  |
| `chaser.thrusters.layout[].position_m` | 3 numbers | needed | In body axes, from the centre of mass. |
| `chaser.thrusters.layout[].exhaust` | 3 numbers | needed | Which way its exhaust leaves; any length. |
| `target` | a group | needed | Its port faces its own x axis. It is held level: x along the orbit, z towards the planet. |
| `target.visual` | `iss` or `starship` |  |  |
| `target.mass_kg` | number > 0 | needed |  |
| `target.inertia_kg_m2` | 3 numbers, each > 0 | needed |  |
| `target.cross_inertia_kg_m2` | 3 numbers | `[0.0, 0.0, 0.0]` | Off the diagonal of the same matrix: xy, xz, yz. |
| `target.port_m` | 3 numbers | needed | From the centre of mass. |
| `target.attitude_hold` | a group | needed | How the target keeps still among its own LVLH axes. |
| `target.attitude_hold.bandwidth_rad_s` | number > 0 | needed |  |
| `target.attitude_hold.max_torque_n_m` | number ≥ 0 |  | None: its thrusters set the limit. |
| `target.attitude_hold.deadband_deg` | number ≥ 0 | `0.0` | About each axis, an error smaller than this is left alone. |
| `target.attitude_hold.deadband_deg_s` | number ≥ 0 | `0.0` |  |
| `target.thrusters` | a group |  | With these it holds itself by pulses, and lets go from contact until the hooks have closed. All of one kind. |
| `target.thrusters.thrust_n` | number > 0 | needed |  |
| `target.thrusters.isp_s` | number > 0 | needed |  |
| `target.thrusters.window_ms` | whole number > 0 | needed | Each fires at most once in this long. |
| `target.thrusters.tick_ms` | whole number > 0 | needed | And for a whole number of these: its shortest pulse. |
| `target.thrusters.layout[]` | a list | needed |  |
| `target.thrusters.layout[].position_m` | 3 numbers | needed | In body axes, from the centre of mass. |
| `target.thrusters.layout[].exhaust` | 3 numbers | needed | Which way its exhaust leaves; any length. |
| `target.start_rate_deg_s` | 3 numbers | `[0.0, 0.0, 0.0]` | At the start, beyond its turning with the orbit. |
| `mechanism` | a group | needed | The soft-capture ring on the chaser: a plate on springs and dampers that give every way. |
| `mechanism.ring_radius_m` | number > 0 | `0.6` |  |
| `mechanism.ring_mass_kg` | number > 0 | `50.0` |  |
| `mechanism.ring_inertia_kg_m2` | number > 0 | `500.0` | With what its actuators' gearing adds. |
| `mechanism.travel_m` | number > 0 | needed | How far ahead of the docking plane it waits. |
| `mechanism.stiffness_n_m` | number > 0 | needed |  |
| `mechanism.damping_n_s_m` | number ≥ 0 | needed |  |
| `mechanism.tilt_stiffness_n_m_rad` | number > 0 | needed |  |
| `mechanism.tilt_damping_n_m_s_rad` | number ≥ 0 | needed |  |
| `mechanism.settle_s` | number > 0 | needed | After capture, before the ring is drawn back. |
| `mechanism.retracted_s` | number > 0 | needed | After capture, when it is fully back. |
| `mechanism.peak_load_n` | number > 0 | needed | It may not pass more than this. |
| `capture_limits` | a group |  | Capture happens inside these. Defaults: IDSS Interface Definition Document, revision F, table 3.3.1.1-2. |
| `capture_limits.closing_m_s` | 2 numbers, each > 0, ≥ 0 | `[0.05, 0.1]` | Least and most speed along the docking axis. |
| `capture_limits.lateral_m_s` | number > 0 | `0.04` | Across it. |
| `capture_limits.pitch_yaw_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.roll_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.lateral_m` | number > 0 | `0.1` | Most the ports may be off centre. |
| `capture_limits.pitch_yaw_deg` | number > 0 | `4.0` |  |
| `capture_limits.roll_deg` | number > 0 | `4.0` |  |
| `flight` | a group | needed |  |
| `flight.phases[]` | a list | needed | `to_m` is where the chaser's docking plane should get to, from the target's port and along the target's axes. A hold keeps it there: that is where the phase before should have ended. |
| `flight.phases[].name` | text | needed |  |
| `flight.phases[].kind` | `hold` or `transfer` or `straight` | needed |  |
| `flight.phases[].to_m` | 3 numbers | needed |  |
| `flight.phases[].duration_s` | number > 0 |  | For a hold or a transfer. |
| `flight.phases[].speed_m_s` | number > 0 |  | For a straight line. |
| `flight.acceleration_m_s2` | number > 0 | needed | In which straight lines gather and lose speed. |
| `flight.bandwidth_rad_s` | number > 0 | needed |  |
| `flight.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.aim_error_m` | 2 numbers | `[0.0, 0.0]` | What a real sensor would get wrong about where the port is, along the target's y and z. |
| `flight.follows_port` | true or false | `False` | Match how fast the target's turning sweeps its port along, not only where the port is. |
| `pair` | a group |  | What the two do once hooked. What two joined craft do, steered by one of them: rest, turn once about one line, rest. |
| `pair.holder` | `chaser` or `target` | needed |  |
| `pair.told` | true or false | `True` | Whether the holder steers the pair, or goes on as though it flew alone. |
| `pair.bandwidth_rad_s` | number > 0 | needed |  |
| `pair.rest_s` | number > 0 | needed |  |
| `pair.turn_deg` | 3 numbers | needed | A rotation vector among the target's own axes as it should lie when level. |
| `pair.rate_deg_s` | number > 0 | needed |  |
| `pair.acceleration_deg_s2` | number > 0 | needed |  |
| `pair.after_s` | number > 0 | needed |  |
| `truth` | a group | needed |  |
| `truth.step_ms` | whole number > 0, ≤ 20 | `20` |  |
| `truth.contact_step_us` | whole number > 0, ≤ 10000 | `5000` |  |
| `truth.hooked_s` | number > 0 | `30.0` | Flown on after the hooks close. |
| `truth.parted_s` | number > 0 | `30.0` | Or after a contact that did not hold. |
| `truth.give_up_s` | number > 0 | needed |  |
| `gates` | a group |  |  |
| `gates.hold_m` | number > 0 | `0.5` | Off its place when a hold ends. |
| `gates.corridor_deg` | number > 0 | `10.0` | Either side of the docking axis, on straight lines. |
| `gates.keep_out_m` | number > 0 |  | Stay this far from the target until on its docking axis. |
| `gates.range_rms_m` | number > 0 | `5.0` |  |
| `gates.last_ten_rms_m` | number > 0 | `0.5` |  |
| `gates.last_ten_s` | number > 0 | `10.0` |  |
| `gates.pair_attitude_deg` | number > 0 | `5.0` | Off, at worst, once hooked. |
| `gates.hooks` | a group |  | What the closed hooks may carry. Defaults: the docking standard, revision F, table 3.3.2.1-2, case 1, for a large craft that holds the attitude of the pair. |
| `gates.hooks.axial_n` | number > 0 | `5000.0` |  |
| `gates.hooks.shear_n` | number > 0 | `5000.0` |  |
| `gates.hooks.torsion_n_m` | number > 0 | `15000.0` |  |
| `gates.hooks.bending_n_m` | number > 0 | `65300.0` |  |
| `reference` | a group |  | A real flight's readings: seconds before contact, and metres between the docking planes. |
| `reference.source` | text | needed |  |
| `reference.range` | list of 2 numbers, each number, ≥ 0 | needed |  |

## Orbital Refuelling

`talaria.orbital_refuelling/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `orbit` | a group | needed | A circle, about a planet that is a point mass. |
| `orbit.mu_m3_s2` | number > 0 | needed |  |
| `orbit.radius_m` | number > 0 | needed |  |
| `ship` | a group | needed | Both ships are this one. See tanks.py for its axes. |
| `ship.dry_mass_kg` | number > 0 | needed |  |
| `ship.inertia_kg_m2` | 3 numbers, each > 0 | needed | Dry, about the centre of mass. |
| `ship.centre_of_mass_m` | number > 0 | needed | Dry: its station. |
| `ship.oxygen` | a group | needed | An upright cylinder with flat ends. |
| `ship.oxygen.bottom_m` | number ≥ 0 | needed | Stations. |
| `ship.oxygen.top_m` | number > 0 | needed |  |
| `ship.oxygen.radius_m` | number > 0 | needed |  |
| `ship.oxygen.density_kg_m3` | number > 0 | needed |  |
| `ship.methane` | a group | needed | An upright cylinder with flat ends. |
| `ship.methane.bottom_m` | number ≥ 0 | needed | Stations. |
| `ship.methane.top_m` | number > 0 | needed |  |
| `ship.methane.radius_m` | number > 0 | needed |  |
| `ship.methane.density_kg_m3` | number > 0 | needed |  |
| `ship.mixture_ratio` | number > 0 | needed | Oxygen to methane, by mass. |
| `ship.thrusters` | a group | needed | Which burn from the same tanks, in the same mixture. All of one kind. |
| `ship.thrusters.thrust_n` | number > 0 | needed |  |
| `ship.thrusters.isp_s` | number > 0 | needed |  |
| `ship.thrusters.window_ms` | whole number > 0 | needed | Each fires at most once in this long. |
| `ship.thrusters.tick_ms` | whole number > 0 | needed | And for a whole number of these: its shortest pulse. |
| `ship.thrusters.layout[]` | a list | needed |  |
| `ship.thrusters.layout[].position_m` | 3 numbers | needed | In body axes, from the centre of mass. |
| `ship.thrusters.layout[].exhaust` | 3 numbers | needed | Which way its exhaust leaves; any length. |
| `ship.visual` | `starship` |  | How to draw it; the dynamics ignore it. |
| `ship.port_m` | number > 0 | needed | Out from the long axis to the docking plane. |
| `ship.connection_m` | number > 0 | needed | The station where propellant crosses, on the docking side. |
| `chaser` | a group | needed |  |
| `chaser.propellant_kg` | number > 0 | needed |  |
| `chaser.afloat` | number ≥ 0, ≤ 1 | `0.5` | How far up its tanks the liquid floats at first: 0 lies at the bottom, 1 at the top. |
| `target` | a group | needed | It keeps its docking side to the planet and its nose along the orbit. |
| `target.propellant_kg` | number > 0 | needed |  |
| `target.afloat` | number ≥ 0, ≤ 1 | `0.5` | How far up its tanks the liquid floats at first: 0 lies at the bottom, 1 at the top. |
| `target.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `mechanism` | a group | needed | Probes on the chaser: one frame on springs and dampers that give every way. |
| `mechanism.tips_m` | list of 2 numbers | needed | Y, and station. |
| `mechanism.mass_kg` | number > 0 | needed |  |
| `mechanism.inertia_kg_m2` | number > 0 | needed | About every axis, with what its actuators' gearing adds. |
| `mechanism.travel_m` | number > 0 | needed |  |
| `mechanism.stiffness_n_m` | number > 0 | needed |  |
| `mechanism.damping_n_s_m` | number ≥ 0 | needed |  |
| `mechanism.tilt_stiffness_n_m_rad` | number > 0 | needed |  |
| `mechanism.tilt_damping_n_m_s_rad` | number ≥ 0 | needed |  |
| `mechanism.lock_s` | number > 0 | needed | After capture, before the two may be locked. |
| `mechanism.peak_load_n` | number > 0 | needed | Neither the probes nor the locks may pass more than this. |
| `capture_limits` | a group | needed | Capture happens inside these. Defaults: IDSS Interface Definition Document, revision F, table 3.3.1.1-2. |
| `capture_limits.closing_m_s` | 2 numbers, each > 0, ≥ 0 | `[0.05, 0.1]` | Least and most speed along the docking axis. |
| `capture_limits.lateral_m_s` | number > 0 | `0.04` | Across it. |
| `capture_limits.pitch_yaw_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.roll_rate_deg_s` | number > 0 | `0.2` |  |
| `capture_limits.lateral_m` | number > 0 | `0.1` | Most the ports may be off centre. |
| `capture_limits.pitch_yaw_deg` | number > 0 | `4.0` |  |
| `capture_limits.roll_deg` | number > 0 | `4.0` |  |
| `flight` | a group | needed |  |
| `flight.phases[]` | a list | needed | `to_m` is where the chaser's docking plane should get to, from the target's port and along the target's axes. A hold keeps it there: that is where the phase before should have ended. |
| `flight.phases[].name` | text | needed |  |
| `flight.phases[].kind` | `hold` or `transfer` or `straight` | needed |  |
| `flight.phases[].to_m` | 3 numbers | needed |  |
| `flight.phases[].duration_s` | number > 0 |  | For a hold or a transfer. |
| `flight.phases[].speed_m_s` | number > 0 |  | For a straight line. |
| `flight.acceleration_m_s2` | number > 0 | needed | In which straight lines gather and lose speed. |
| `flight.bandwidth_rad_s` | number > 0 | needed |  |
| `flight.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.aim_error_m` | 2 numbers | `[0.0, 0.0]` | What a real sensor would get wrong about where the port is, along the target's y and z. |
| `flight.follows_port` | true or false | `False` | Match how fast the target's turning sweeps its port along, not only where the port is. |
| `stack` | a group | needed | What the two do once joined, one after another. |
| `stack.rest_s` | number > 0 | needed | Hold still. |
| `stack.settling_m_s2` | number ≥ 0 | needed | Then push along the long axis, so that liquid lies at the bottom. |
| `stack.settle_s` | number > 0 | needed | For this long before the valves open. |
| `stack.moved_kg` | number > 0 | needed |  |
| `stack.flow_kg_s` | number > 0 | needed | Both propellants together. |
| `stack.ramp_s` | number > 0 | needed | For a valve to open or to close. |
| `stack.after_s` | number > 0 | needed | Hold still again. |
| `stack.bandwidth_rad_s` | number > 0 | needed |  |
| `truth` | a group | needed |  |
| `truth.step_ms` | whole number > 0, ≤ 20 | `20` |  |
| `truth.contact_step_us` | whole number > 0, ≤ 10000 | `5000` |  |
| `truth.parted_s` | number > 0 | `30.0` | Flown on after a contact that did not hold. |
| `truth.give_up_s` | number > 0 | needed | To be docked by. |
| `gates` | a group |  |  |
| `gates.hold_m` | number > 0 | `0.5` | Off its place when a hold ends. |
| `gates.corridor_deg` | number > 0 | `10.0` | Either side of the docking axis, on straight lines. |
| `gates.attitude_deg` | number > 0 | `5.0` | Off, at worst, once joined. |

## Orbital Capture

`talaria.orbital_capture/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `orbit` | a group | needed | A circle, about a planet that is a point mass. |
| `orbit.mu_m3_s2` | number > 0 | needed |  |
| `orbit.radius_m` | number > 0 | needed |  |
| `chaser` | a group | needed | Its deck faces along x. Mass and inertia include the arms, open. |
| `chaser.visual` | `clearspace_1` |  | How to draw it; the dynamics ignore it. |
| `chaser.mass_kg` | number > 0 | needed |  |
| `chaser.inertia_kg_m2` | 3 numbers, each > 0 | needed |  |
| `chaser.deck_m` | number > 0 | needed | From the centre of mass forward to the tops of the deck's pads. |
| `chaser.deck_half_m` | number > 0 | needed | The deck is a square plate for contact. |
| `chaser.pads_m` | number > 0 | needed | From the x axis to each pad, along y and along z. |
| `chaser.friction` | number > 0 | needed |  |
| `chaser.thrusters` | a group | needed | All of one kind. |
| `chaser.thrusters.thrust_n` | number > 0 | needed |  |
| `chaser.thrusters.isp_s` | number > 0 | needed |  |
| `chaser.thrusters.window_ms` | whole number > 0 | needed | Each fires at most once in this long. |
| `chaser.thrusters.tick_ms` | whole number > 0 | needed | And for a whole number of these: its shortest pulse. |
| `chaser.thrusters.layout[]` | a list | needed |  |
| `chaser.thrusters.layout[].position_m` | 3 numbers | needed | In body axes, from the centre of mass. |
| `chaser.thrusters.layout[].exhaust` | 3 numbers | needed | Which way its exhaust leaves; any length. |
| `chaser.arms[]` | a list | needed | One kind of arm, and where each of them stands round the craft's x axis. |
| `chaser.arms[].name` | text | needed |  |
| `chaser.arms[].around_deg` | list of number | needed | From y towards z. |
| `chaser.arms[].forward_m` | number | needed | Its root, from the craft's centre of mass. |
| `chaser.arms[].outward_m` | number > 0 | needed |  |
| `chaser.arms[].hooks` | true or false | `False` | Its end goes behind the client, and keeps it from leaving. |
| `chaser.arms[].links[]` | a list | needed | A flat bar with round edges, and the joint at its root. At angle zero it goes straight on from the one before; a positive angle turns it outwards. |
| `chaser.arms[].links[].length_m` | number > 0 | needed |  |
| `chaser.arms[].links[].width_m` | number > 0 | needed |  |
| `chaser.arms[].links[].thick_m` | number > 0 | needed |  |
| `chaser.arms[].links[].mass_kg` | number > 0 | needed |  |
| `chaser.arms[].links[].stiffness_n_m_rad` | number > 0 | needed |  |
| `chaser.arms[].links[].damping_n_m_s_rad` | number ≥ 0 | needed |  |
| `chaser.arms[].links[].torque_n_m` | number > 0 | needed | The most its motor gives. |
| `chaser.arms[].links[].open_deg` | number | needed |  |
| `chaser.arms[].links[].caged_deg` | number | needed | Round the client and not touching it. |
| `chaser.arms[].links[].closed_deg` | number | needed | Where it would go if nothing were in the way. |
| `target` | a group | needed | A box. Its x axis points out of the face that is approached. |
| `target.visual` | `proba_1` |  |  |
| `target.size_m` | 3 numbers, each > 0 | needed |  |
| `target.mass_kg` | number > 0 | needed |  |
| `target.inertia_kg_m2` | 3 numbers, each > 0 | needed | About its centre of mass. |
| `target.cross_inertia_kg_m2` | 3 numbers | `[0.0, 0.0, 0.0]` | Off the diagonal of the same matrix: xy, xz, yz. |
| `target.centre_of_mass_m` | 3 numbers | `[0.0, 0.0, 0.0]` | From the middle of the box. |
| `target.turned_deg` | 3 numbers | `[0.0, 0.0, 0.0]` | At the start, from its LVLH axes, as a rotation vector. |
| `target.tumble_deg_s` | 3 numbers | needed | At the start, in its own axes. |
| `believed` | a group | needed | What the flight software takes the target's mass to be, and its inertia about the middle of the box. It is not told the true ones. |
| `believed.mass_kg` | number > 0 | needed |  |
| `believed.inertia_kg_m2` | 3 numbers, each > 0 | needed |  |
| `flight` | a group | needed |  |
| `flight.hold_m` | 3 numbers | needed | The servicer from the client, in the client's LVLH_ROTATING. |
| `flight.hold_s` | number > 0 | needed |  |
| `flight.meeting` | a group | needed | A smooth way from the hold to a place that turns with the client. When to arrive is chosen for the least pushing. |
| `flight.meeting.earliest_s` | number > 0 | needed |  |
| `flight.meeting.latest_s` | number > 0 | needed |  |
| `flight.meeting.keep_out_m` | number > 0 | needed | Between centres, all the way. |
| `flight.meeting.acceleration_m_s2` | number > 0 | needed | The most that it may ask for. |
| `flight.meeting.renew_s` | number > 0 | `10.0` | A tumble is only roughly foreseen, so the path is redrawn this often. |
| `flight.final_m` | number > 0 | needed | Where the meeting ends and the straight way in starts. |
| `flight.trigger_m` | number > 0 | needed | Where the arms start to close,. |
| `flight.envelope_m` | number > 0 | needed | If the client is no further than this off the way in. |
| `flight.speed_m_s` | number > 0 | needed | On the way in. |
| `flight.acceleration_m_s2` | number > 0 | needed | In which it is gathered. |
| `flight.bandwidth_rad_s` | number > 0 | needed |  |
| `flight.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.steers_while_enclosing` | true or false | `False` | From the trigger until the client is touched. The real one lets go at the trigger. |
| `closing` | a group | needed |  |
| `closing.enclosing_s` | number > 0 | needed | From open to a cage. |
| `closing.gripping_s` | number > 0 | needed | From a cage to where the client stops them. |
| `closing.settle_s` | number > 0 | `5.0` | And then, before the pair is trusted to be one. |
| `stop` | a group | needed | What the pair does once held: slows evenly to rest among its LVLH axes, and stays so. |
| `stop.rest_s` | number ≥ 0 | needed | First, untouched. |
| `stop.slowing_deg_s2` | number > 0 | needed |  |
| `stop.bandwidth_rad_s` | number > 0 | needed |  |
| `stop.steady_s` | number > 0 | needed |  |
| `truth` | a group | needed |  |
| `truth.step_ms` | whole number > 0, ≤ 20 | `10` |  |
| `truth.contact_step_us` | whole number > 0, ≤ 10000 | `2000` |  |
| `truth.parted_s` | number > 0 | `10.0` | Flown on after the target is lost. |
| `truth.give_up_s` | number > 0 | needed |  |
| `truth.first_arm_late_s` | number ≥ 0 | `0.0` | A fault that the flight software is not told of: the first arm starts this much late. |
| `gates` | a group |  |  |
| `gates.lateral_m` | number > 0 | `0.05` | When the arms start to close. |
| `gates.misaligned_deg` | number > 0 | `3.0` |  |
| `gates.lateral_m_s` | number > 0 | `0.02` |  |
| `gates.mismatch_deg_s` | number > 0 | `0.3` |  |
| `gates.peak_load_n` | number > 0 | `200.0` | From any one arm or the deck, over a fiftieth of a second. |
| `gates.pair_attitude_deg` | number > 0 | `5.0` |  |

## Tower Catch

`talaria.tower_catch/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `gravity_m_s2` | number > 0 | needed |  |
| `air` | a group | needed | An atmosphere in which density falls evenly with height, and a steady wind. |
| `air.density_kg_m3` | number > 0 | needed | At the frame's zero height. |
| `air.scale_height_m` | number > 0 | needed |  |
| `air.wind_m_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `ship` | a group | needed |  |
| `ship.dry_mass_kg` | number > 0 | needed |  |
| `ship.inertia_kg_m2` | 3 numbers, each > 0 | needed | At the starting mass; falls in step with it. |
| `ship.centre_of_mass_m` | number > 0 | needed | From the tail; stays put. |
| `ship.shape` | a group | needed |  |
| `ship.shape.length_m` | number > 0 | needed |  |
| `ship.shape.radius_m` | number > 0 | needed |  |
| `ship.shape.nose_length_m` | number > 0 | needed | A pointed arch, tangent to the barrel. |
| `ship.shape.crossflow_drag` | number > 0 | needed | Of an endless cylinder, by its area seen from the side. |
| `ship.shape.nose_drag` | number ≥ 0 | needed | Flow straight at the nose, by cross-section. |
| `ship.shape.tail_drag` | number ≥ 0 | needed |  |
| `ship.shape.forward` | a group | needed | Two flaps, mirrored in y. This describes the one on the +y side, spread flat. |
| `ship.shape.forward.hinge_m` | 3 numbers | needed | The point on the hinge line level with the middle of the flap's area. |
| `ship.shape.forward.hinge_along` | 3 numbers | needed | Towards the nose. |
| `ship.shape.forward.reach` | 3 numbers | needed | From the hinge out to the middle of the area, as a direction. |
| `ship.shape.forward.reach_m` | number > 0 | needed |  |
| `ship.shape.forward.area_m2` | number > 0 | needed | Of one. |
| `ship.shape.forward.drag_coefficient` | number > 0 | needed | Face on. |
| `ship.shape.forward.folded_deg` | number > 0, ≤ 90 | needed |  |
| `ship.shape.forward.rate_deg_s` | number > 0 | needed |  |
| `ship.shape.aft` | a group | needed | Two flaps, mirrored in y. This describes the one on the +y side, spread flat. |
| `ship.shape.aft.hinge_m` | 3 numbers | needed | The point on the hinge line level with the middle of the flap's area. |
| `ship.shape.aft.hinge_along` | 3 numbers | needed | Towards the nose. |
| `ship.shape.aft.reach` | 3 numbers | needed | From the hinge out to the middle of the area, as a direction. |
| `ship.shape.aft.reach_m` | number > 0 | needed |  |
| `ship.shape.aft.area_m2` | number > 0 | needed | Of one. |
| `ship.shape.aft.drag_coefficient` | number > 0 | needed | Face on. |
| `ship.shape.aft.folded_deg` | number > 0, ≤ 90 | needed |  |
| `ship.shape.aft.rate_deg_s` | number > 0 | needed |  |
| `ship.engines` | a group | needed | Alike engines that push up the body's z axis from below its centre of mass. |
| `ship.engines.thrust_n` | number > 0 | needed | Of one, at full throttle. |
| `ship.engines.isp_s` | number > 0 | needed |  |
| `ship.engines.least_throttle` | number > 0, < 1 | needed |  |
| `ship.engines.throttle_rate_per_s` | number > 0 | needed |  |
| `ship.engines.gimbal_deg` | number > 0, ≤ 30 | needed |  |
| `ship.engines.gimbal_rate_deg_s` | number > 0 | needed |  |
| `ship.engines.pivot_height_m` | number | needed | From the tail. |
| `ship.engines.positions_m` | list of 2 numbers | needed | Body x and y. |
| `ship.roll_torque_n_m` | number ≥ 0 | needed | Cold gas, used when one engine is left. |
| `ship.pins` | a group | needed | Flat steel pads under two fairings, one each side. |
| `ship.pins.height_m` | number > 0 | needed | Of their undersides, from the tail. |
| `ship.pins.inner_m` | number > 0 | needed | From the axis. |
| `ship.pins.outer_m` | number > 0 | needed |  |
| `ship.pins.width_m` | number > 0 | needed | Along the arms. |
| `ship.visual` | `starship` |  | Which model a viewer may draw. |
| `tower` | a group | needed |  |
| `tower.name` | text | needed |  |
| `tower.bearing_deg` | number ≥ 0, < 360 | needed | Which way the arms point, from north. |
| `tower.catch_m` | number > 0 | needed | From the tower's middle out to the middle of the ship. |
| `tower.rail_height_m` | number > 0 | needed |  |
| `tower.rail_inner_m` | number > 0 | needed | From the middle line between the arms. |
| `tower.rail_width_m` | number > 0 | needed |  |
| `tower.rail_length_m` | number > 0 | needed | Centred on the catch. |
| `tower.stiffness_n_m` | number > 0 | needed | Each arm. |
| `tower.damping_n_s_m` | number > 0 | needed |  |
| `tower.travel_m` | number > 0 | needed |  |
| `tower.moving_mass_kg` | number > 0 | needed | Each arm. |
| `tower.friction` | number > 0 | needed |  |
| `tower.rocking_m` | number ≥ 0 | needed | Moment that resists the ship's rocking on its pins, over the load. |
| `initial` | a group | needed | Belly down, nose along the arms. Positions are of the pins as if upright, from the arms. |
| `initial.along_m` | number | needed |  |
| `initial.across_m` | number | needed |  |
| `initial.above_m` | number > 0 | needed |  |
| `initial.along_m_s` | number | needed |  |
| `initial.across_m_s` | number | needed |  |
| `initial.sink_m_s` | number ≥ 0 | needed |  |
| `initial.mass_kg` | number > 0 | needed |  |
| `flight` | a group | needed |  |
| `flight.period_ms` | whole number > 0 | needed |  |
| `flight.fall` | a group | needed | Belly down and nose along the arms, leaning a little to steer. |
| `flight.fall.along_speed_m_s` | number | needed | To hold, and. |
| `flight.fall.along_at_ignition_m` | number | needed | Where to be when the engines light. |
| `flight.fall.position_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.fall.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.fall.max_tilt_deg` | number > 0 | needed |  |
| `flight.flip` | a group | needed |  |
| `flight.flip.ignition_height_m` | number > 0 | needed | Of the pins above the arms. |
| `flight.flip.light_every_s` | number ≥ 0 | needed | The engines start one after another. |
| `flight.flip.begin_s` | number ≥ 0 | needed | From the first engine lit to the turn's start. |
| `flight.flip.duration_s` | number > 0 | needed | Of the turn. |
| `flight.flip.past_upright_deg` | number ≥ 0, ≤ 45 | needed | Leaning back, to lose speed along. |
| `flight.flip.throttle` | number > 0, ≤ 1 | needed |  |
| `flight.phases[]` | a list | needed | Fly to a place and velocity by D'Souza's law, on so many engines, in a set time. |
| `flight.phases[].name` | text | needed |  |
| `flight.phases[].engines` | whole number ≥ 1 | needed |  |
| `flight.phases[].target_m` | 3 numbers | needed | Along, across and above the arms. Along may be left out: then it is wherever the craft gets to with the least jerk. |
| `flight.phases[].velocity_m_s` | 3 numbers | needed |  |
| `flight.phases[].push_m_s2` | 2 numbers | `[0.0, 0.0]` | To be speeding up by at the end, along and across. |
| `flight.phases[].duration_s` | number > 0 | needed |  |
| `flight.capture` | a group | needed |  |
| `flight.capture.engines` | whole number ≥ 1 | needed |  |
| `flight.capture.descent_speed_m_s` | number > 0 | needed |  |
| `flight.capture.speed_gain_per_s` | number > 0 | needed |  |
| `flight.capture.position_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.capture.max_lean_deg` | number > 0 | needed |  |
| `flight.capture.steady_s` | number > 0 | needed | The most it may take, from the first touch, to stand up and stop turning on its last engine. |
| `flight.position_bandwidth_rad_s` | number > 0 | needed | With which a phase's plan is followed: along the ground by leaning, and upward by throttle. |
| `flight.height_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.max_lean_deg` | number > 0 | needed |  |
| `flight.attitude_bandwidth_rad_s` | number > 0 | needed |  |
| `flight.roll_bandwidth_rad_s` | number > 0 | needed | Engines near the axis roll a craft slowly. |
| `flight.max_turn_rate_deg_s` | number > 0 | needed | Outside the flip. |
| `truth` | a group |  |  |
| `truth.step_ms` | whole number > 0, ≤ 20 | `10` |  |
| `truth.contact_step_us` | whole number > 0, ≤ 2000 | `500` |  |
| `truth.settle_s` | number > 0 | `10.0` |  |
| `truth.give_up_s` | number > 0 | `120.0` |  |
| `truth.dead_engines` | list of whole number ≥ 0 | `[]` | Engines that never light. The flight software is not told. |
| `truth.thicker_air` | number > 0 | `1.0` | The real air's density over what the flight software believes. It is not told this either. |
| `gates` | a group | needed | What a catch may ask of the arms and the ship. |
| `gates.sink_rate_m_s` | number > 0 | needed |  |
| `gates.drift_m_s` | number > 0 | needed |  |
| `gates.along_m` | number > 0 | needed |  |
| `gates.across_m` | number > 0 | needed |  |
| `gates.lean_deg` | number > 0 | needed |  |
| `gates.twist_deg` | number > 0 | needed | Of the pins about the vertical, from square to the arms. |
| `gates.peak_load` | number > 0 | needed | On both arms, in weights. |
| `gates.flip_rate_deg_s` | number > 0 | `60.0` |  |
| `gates.altitude_rms_m` | number > 0 | `20.0` |  |
| `gates.burn_time_s` | number > 0 | `1.0` |  |
| `reference` | a group |  | A real landing, on a clock that stops when its last engine does. |
| `reference.source` | text | needed |  |
| `reference.altitude` | list of 2 numbers, each > 0 | needed | When the altitude shown changed, and the altitude at which it does. |
| `reference.first_engine_s` | number > 0 | needed | Before the last engine stopped. |

## Sky Crane

`talaria.sky_crane/1`

| Field | Accepts | If left out | Meaning |
|---|---|---|---|
| `gravity_m_s2` | number > 0 | needed |  |
| `stage` | a group | needed |  |
| `stage.visual` | `sky_crane` |  | How to draw it; the dynamics ignore it. |
| `stage.dry_mass_kg` | number > 0 | needed | With no propellant. |
| `stage.propellant_kg` | number > 0 | needed | In its tanks at the start. |
| `stage.inertia_kg_m2` | 3 numbers, each > 0 | needed | At the start; falls in step with mass. |
| `stage.height_m` | number > 0 | needed | Its centre of mass over the rover's wheels, legs down, while joined. |
| `stage.engines` | a group | needed | Its throttled engines. Fixed to the stage, each with a throttle of its own. |
| `stage.engines.least_n` | number > 0 | needed | As told, when it is in use. |
| `stage.engines.most_n` | number > 0 | needed |  |
| `stage.engines.idle_n` | number ≥ 0 | needed | When it is not, but still lit. |
| `stage.engines.slew_n_s` | number > 0 | needed | How fast its thrust changes. |
| `stage.engines.impulse` | list of 2 numbers, each > 0 | needed | Thrust N, Isp s. |
| `stage.engines.layout[]` | a list | needed |  |
| `stage.engines.layout[].position_m` | 3 numbers | needed | From the stage's centre of mass, in its axes. |
| `stage.engines.layout[].exhaust` | 3 numbers | needed | Which way its exhaust leaves; any length. |
| `stage.engines.layout[].lowers` | true or false | needed | Still burning while the rover is lowered. |
| `rover` | a group | needed |  |
| `rover.visual` | `perseverance` |  |  |
| `rover.mass_kg` | number > 0 | needed | Legs and wheels included. |
| `rover.body_inertia_kg_m2` | 3 numbers, each > 0 | needed | Without them. |
| `rover.body_height_m` | number > 0 | needed | Of the body's centre of mass, above the ground it stands on. |
| `rover.body_size_m` | 3 numbers | needed | The box that touches the ground if it tips over. |
| `rover.eyes_m` | 3 numbers, each 3 numbers | needed | Where the bridles are tied, above the same ground. |
| `rover.legs` | a group | needed | Left and right are alike. Places are ahead of the rover's middle wheels, and above the ground they would stand on. |
| `rover.legs.pivot_m` | 2 numbers, each number, > 0 | needed | Of the rocker, on the body's side. |
| `rover.legs.bogie_m` | 2 numbers, each number, > 0 | needed | Where the pair of rear wheels hinges. |
| `rover.legs.wheels_ahead_m` | 3 numbers | needed | Front, middle, rear. |
| `rover.legs.wheels_out_m` | number > 0 | needed | From the middle line. |
| `rover.legs.wheel_radius_m` | number > 0 | needed | To the tread. |
| `rover.legs.wheel_width_m` | number > 0 | needed | Along its axle. |
| `rover.legs.rocker_kg` | number > 0 | needed | At the pivot. |
| `rover.legs.front_kg` | number > 0 | needed | Each part is a rod, and carries its wheels. |
| `rover.legs.rear_kg` | number > 0 | needed | From the pivot to the bogie. |
| `rover.legs.bogie_kg` | number > 0 | needed | From the middle wheel to the rear one. |
| `rover.legs.wheel_kg` | number > 0 | needed | Each. |
| `rover.legs.stowed_deg` | number > 0, < 90 | needed | How far up each folds. |
| `rover.legs.spring_n_m_rad` | number > 0 | needed | What brings them down, with their own weight. |
| `rover.legs.damping_n_m_s_rad` | number > 0 | needed | Of the same hinges. |
| `bridles` | a group | needed | Three alike, from one point at the stage's centre of mass. |
| `bridles.stiffness_n` | number > 0 | needed | Of a metre of one. |
| `bridles.damping_n_s` | number ≥ 0 | needed | The same. |
| `ground` | a group | needed |  |
| `ground.slope_deg` | number ≥ 0, < 45 | needed | Of the flat ground under the rover. |
| `ground.downhill_deg` | number ≥ 0, < 360 | needed | From north. |
| `ground.friction` | number > 0 | needed | Between wheels and ground. |
| `ground.stage_falls_at_m` | number | `0.0` | Height of the ground where the stage comes down, from here. |
| `initial` | a group | needed | Of the stage's centre of mass. Angles are heading of its front, then pitch, then roll. |
| `initial.position_m` | 3 numbers | needed |  |
| `initial.velocity_m_s` | 3 numbers | needed |  |
| `initial.heading_deg` | number ≥ 0, < 360 | needed |  |
| `initial.pitch_deg` | number | `0.0` | Front down. |
| `initial.roll_deg` | number | `0.0` | Left side up. |
| `initial.turning_deg_s` | 3 numbers | `[0.0, 0.0, 0.0]` |  |
| `flight` | a group | needed |  |
| `flight.period_us` | whole number > 0 | needed | Between two orders. |
| `flight.heading_deg` | number ≥ 0, < 360 | needed | Of the rover's front, from north. |
| `flight.free_fall_s` | number > 0 | needed | Before any engine is lit. |
| `flight.warm_up` | a group | needed | Engines lit, not yet steering. |
| `flight.warm_up.thrust_n` | number > 0 | needed | Each engine, whatever the attitude. |
| `flight.warm_up.duration_s` | number > 0 | needed | Of the warm-up. |
| `flight.turn_s` | number > 0 | needed | To the attitude the divert starts with. |
| `flight.approach` | a group | needed | The divert. The divert: to straight above the target, sinking steadily. |
| `flight.approach.duration_s` | number > 0 | needed | Of the divert. |
| `flight.approach.height_m` | number > 0 | needed | At its end. |
| `flight.approach.sink_m_s` | number > 0 | needed | At its end. |
| `flight.deceleration_m_s2` | number > 0 | needed | While slowing to lower the rover. |
| `flight.lowering_from_m` | number > 0 | needed | Where four engines take over. |
| `flight.lowering_sink_m_s` | number > 0 | needed | From there until the rover is down. |
| `flight.settle_s` | number > 0 | needed | On four engines, before the rover is let go. |
| `flight.pay_out` | a group | needed |  |
| `flight.pay_out.lowered_m` | number > 0 | needed | How much further below the stage the rover ends. |
| `flight.pay_out.duration_s` | number > 0 | needed | Of paying out. |
| `flight.pay_out.gathering_s` | number ≥ 0 | needed | Speed, at the start of that. |
| `flight.pay_out.slowing_s` | number > 0 | needed | At its end. |
| `flight.pay_out.legs_after_s` | number ≥ 0 | needed | From the rover's release to that of its legs. |
| `flight.deploy_s` | number > 0 | needed | From letting go to watching for the ground. |
| `flight.watch` | a group | needed | The rover is down when, over a while, the thrust asked for holds up too little mass, and has settled. |
| `flight.watch.starts` | `ready` or `deploy` | `ready` |  |
| `flight.watch.window_s` | number > 0 | needed | How long it looks back. |
| `flight.watch.mean_kg` | number > 0 | needed | Below this, and. |
| `flight.watch.spread_kg` | number > 0 | needed | With a standard deviation below this. |
| `flight.fly_away` | a group | needed |  |
| `flight.fly_away.stop_s` | number > 0 | needed | Holding still over the rover, until the bridles are cut. |
| `flight.fly_away.hover_s` | number > 0 | needed | And after. |
| `flight.fly_away.lean_deg` | number > 0, < 90 | needed |  |
| `flight.fly_away.turn_s` | number > 0 | needed | To lean over. |
| `flight.fly_away.burn_s` | number > 0 | needed | That included. |
| `flight.fly_away.thrust_n` | number > 0 | needed | Each engine, nothing correcting it. |
| `flight.fly_away.bearing_deg` | number ≥ 0, < 360 | needed | Which way, from north. |
| `flight.alone` | a group | needed | One body, with or without the rover. Each in radians a second. Every loop is critically damped. |
| `flight.alone.attitude` | number > 0 | needed | Turning. |
| `flight.alone.height` | number > 0 | needed | Up and down. |
| `flight.alone.steering` | number > 0 | needed | Along the ground, by leaning. |
| `flight.hanging` | a group | needed | Two, with ropes between them. Each in radians a second. Every loop is critically damped. |
| `flight.hanging.attitude` | number > 0 | needed | Turning. |
| `flight.hanging.height` | number > 0 | needed | Up and down. |
| `flight.hanging.steering` | number > 0 | needed | Along the ground, by leaning. |
| `flight.max_lean_deg` | number > 0, < 80 | needed | It never asks for more. |
| `truth` | a group |  |  |
| `truth.steps` | whole number > 0, ≤ 50 | `4` | In each control period, while flying,. |
| `truth.hanging_steps` | whole number > 0, ≤ 200 | `10` | While ropes are out,. |
| `truth.contact_steps` | whole number > 0, ≤ 500 | `20` | And near the ground. |
| `truth.throttle_steps` | whole number > 0, ≤ 20 | `1` | How often thrust follows its order. |
| `truth.extra_thrust_n` | number | `0.0` | From each engine in use. The flight software is not told. |
| `truth.give_up_s` | number > 0 | `180.0` |  |
| `gates` | a group |  | What a landing asks for. |
| `gates.sink_m_s` | number > 0 | `0.75` |  |
| `gates.sink_off_m_s` | number > 0 | `0.1` |  |
| `gates.drift_m_s` | number > 0 | `0.3` |  |
| `gates.box_m` | number > 0 | `0.3` | Wide, east and north, that the stage keeps to once it slows. |
| `gates.swing_deg` | number > 0 | `1.0` |  |
| `gates.tilt_deg` | number > 0 | `30.0` |  |
| `gates.left_in_bridles_n` | number > 0 | `50.0` | When they are cut. |
| `gates.dragged_m` | number > 0 | `0.1` | The rover, from then on. |
| `gates.flies_m` | number > 0 | `150.0` |  |
| `reference` | a group |  | The real landing, on a clock that starts with the run. |
| `reference.source` | text | needed |  |
| `reference.track` | list of 4 numbers, each number, ≥ 0 | needed | Seconds, then east, north and up of the stage's centre of mass. |
| `reference.track_rms_m` | number > 0 | needed | The most this flight may differ. |
| `reference.used_kg` | number > 0 | needed | Propellant, from the first engine lit to the bridles cut. |
| `reference.used_off` | number > 0 | needed | Share of it. |
| `reference.sensed_s` | number > 0 | needed | From the first wheel down to the ground being noticed. |
| `reference.sensed_off_s` | number > 0 | needed |  |
| `reference.flew_m` | number > 0 | needed | The stage, from the rover to where it fell. |
| `reference.flew_off` | number > 0 | needed | Share of it. |
