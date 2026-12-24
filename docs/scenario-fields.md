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
| `replanning` | a group |  | Plan again in flight, from wherever navigation says the lander is. |
| `replanning.every_s` | number > 0 | needed | Time between requests; a whole number of control periods. |
| `replanning.lead_s` | number > 0 | `0.5` | The new plan starts this long after it is asked for. A later answer is thrown away. |
| `replanning.solve_s` | number ≥ 0 | `0.2` | How long the solver is taken to need. Stated, not measured, so that a run repeats. |
| `replanning.min_to_go_s` | number > 0 | `5.0` | Ask for no new plan closer to the end than this. |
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
