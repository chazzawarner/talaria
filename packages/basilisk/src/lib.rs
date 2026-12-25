//! Basilisk's dynamics, linked directly.
//!
//! - [`PointMass`]: a lander with engine limits, which finds the exact nanosecond of ground contact
//!   or an empty tank. Basilisk on its own would step over both.
//! - [`Craft`]: one rigid spacecraft that can turn.
//! - [`Scene`]: bodies that touch, with joints and latches, on Basilisk's MuJoCo layer. On the ground
//!   or in orbit.
//!
//! Basilisk integrates the motion in all of them.

use std::{fmt, sync::Mutex};

mod craft;
#[cfg(feature = "python")]
mod python;
mod scene;

pub use craft::{Craft, CraftState, Gravity, Push};
pub use scene::{Air, Body, Orbit, Plate, Rope, Scene, Slice, Totals};

pub const STANDARD_GRAVITY_M_S2: f64 = 9.80665;
/// Longest single integration step (Basilisk's fourth-order Runge-Kutta).
pub const MAX_STEP_NS: u64 = 20_000_000;
/// Upstream commit of the vendored source.
pub const BASILISK_COMMIT: &str = "afdd5e70015728428a10919774adaf7e0b59c0c3";

/// Basilisk numbers its modules from global counters, on creation and on destruction.
static LIFECYCLE: Mutex<()> = Mutex::new(());

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Vehicle {
    pub dry_mass_kg: f64,
    pub min_thrust_n: f64,
    pub max_thrust_n: f64,
    pub isp_s: f64,
    /// Thrust delivered over thrust commanded. Propellant flow follows the command.
    pub thrust_scale: f64,
}

/// Metres, metres per second and kilograms, in a flat frame with z up and the ground at zero.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct State {
    pub time_ns: u64,
    pub position_m: [f64; 3],
    pub velocity_m_s: [f64; 3],
    pub mass_kg: f64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Event {
    None,
    GroundContact,
    PropellantExhausted,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Advance {
    pub state: State,
    pub applied_force_n: [f64; 3],
    pub saturated: bool,
    pub event: Event,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    /// A vehicle, state, gravity or force that is not physical.
    Invalid(&'static str),
    /// `until_ns` is not later than the current time.
    NotInFuture,
    /// Basilisk raised an error.
    Basilisk,
    /// The scene has no body, joint, site or latch of that name.
    NoSuchName(String),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Self::Invalid(what) => write!(f, "{what}"),
            Self::NotInFuture => write!(f, "until_ns must be in the future"),
            Self::Basilisk => write!(f, "Basilisk failed; its message is on standard error"),
            Self::NoSuchName(name) => write!(f, "nothing in the scene is called {name:?}"),
        }
    }
}

impl std::error::Error for Error {}

/// Below this the square of a force loses digits, so it is scaled up first.
const TINY_N: f64 = 1e-100;

fn norm(v: [f64; 3]) -> f64 {
    v.iter().map(|x| x * x).sum::<f64>().sqrt()
}

/// Any inertia will do: nothing turns a point mass.
const POINT_INERTIA: [[f64; 3]; 3] = [[900.0, 0.0, 0.0], [0.0, 900.0, 0.0], [0.0, 0.0, 900.0]];

struct Simulation(Craft);

impl Simulation {
    fn new(vehicle: &Vehicle, gravity: [f64; 3], start: State) -> Result<Self, Error> {
        let start = CraftState {
            time_ns: start.time_ns,
            position_m: start.position_m,
            velocity_m_s: start.velocity_m_s,
            mass_kg: start.mass_kg,
            sigma: [0.0; 3],
            omega_rad_s: [0.0; 3],
        };
        let gravity = Gravity::Uniform(gravity);
        Craft::new(vehicle.dry_mass_kg, POINT_INERTIA, gravity, start).map(Self)
    }

    fn step(&mut self, force: [f64; 3], flow: f64, until_ns: u64) -> Result<State, Error> {
        let push = Push {
            force_world_n: force,
            flow_kg_s: flow,
            ..Push::default()
        };
        let s = self.0.step(&push, until_ns)?;
        Ok(State {
            time_ns: s.time_ns,
            position_m: s.position_m,
            velocity_m_s: s.velocity_m_s,
            mass_kg: s.mass_kg,
        })
    }
}

pub struct PointMass {
    vehicle: Vehicle,
    gravity: [f64; 3],
    simulation: Simulation,
    state: State,
}

impl PointMass {
    pub fn new(vehicle: Vehicle, gravity_m_s2: [f64; 3], state: State) -> Result<Self, Error> {
        let v = &vehicle;
        let positive = |x: f64| x.is_finite() && x > 0.0;
        if ![v.dry_mass_kg, v.isp_s, v.thrust_scale, v.max_thrust_n]
            .into_iter()
            .all(positive)
            || !(0.0..v.max_thrust_n).contains(&v.min_thrust_n)
        {
            return Err(Error::Invalid("the vehicle is not physical"));
        }
        if !positive(norm(gravity_m_s2)) {
            return Err(Error::Invalid("gravity must be finite and not zero"));
        }
        if !norm(state.position_m).is_finite()
            || !norm(state.velocity_m_s).is_finite()
            || !(v.dry_mass_kg..f64::INFINITY).contains(&state.mass_kg)
        {
            return Err(Error::Invalid(
                "the state is not finite, or lighter than the dry vehicle",
            ));
        }
        let simulation = Simulation::new(&vehicle, gravity_m_s2, state)?;
        Ok(Self {
            vehicle,
            gravity: gravity_m_s2,
            simulation,
            state,
        })
    }

    pub fn state(&self) -> State {
        self.state
    }

    /// Holds a force until `until_ns`, or until the ground or an empty tank ends the step early.
    ///
    /// A force outside the engine's range is brought to the nearest limit. A zero force turns the
    /// engine off, and so does an empty tank. Events are found to the nanosecond.
    pub fn advance(&mut self, force_n: [f64; 3], until_ns: u64) -> Result<Advance, Error> {
        if until_ns <= self.state.time_ns {
            return Err(Error::NotInFuture);
        }
        if !norm(force_n).is_finite() {
            return Err(Error::Invalid("the force is not finite"));
        }
        let largest = force_n.iter().fold(0.0_f64, |a, x| a.max(x.abs()));
        let unit = if largest > 0.0 && largest < TINY_N {
            largest
        } else {
            1.0
        };
        let magnitude = norm(force_n.map(|x| x / unit));
        let asked = magnitude * unit;
        let v = self.vehicle;
        let propellant = self.state.mass_kg - v.dry_mass_kg;
        let running = largest > 0.0 && propellant > 0.0;
        let thrust = if running {
            asked.clamp(v.min_thrust_n, v.max_thrust_n)
        } else {
            0.0
        };
        let force = if running {
            force_n.map(|x| x / unit / magnitude * thrust * v.thrust_scale)
        } else {
            [0.0; 3]
        };
        let flow = thrust / (v.isp_s * STANDARD_GRAVITY_M_S2);

        // The last whole nanosecond with propellant left. `as` saturates if that is never.
        let burn_ns = (propellant / flow * 1e9) as u64;
        let dry_ns = self.state.time_ns.saturating_add(burn_ns);
        let runs_dry = flow > 0.0 && dry_ns <= until_ns;
        let end_ns = if runs_dry { dry_ns } else { until_ns };

        let mut event = Event::None;
        while self.state.time_ns < end_ns {
            let before = self.state;
            let next = end_ns.min(before.time_ns + MAX_STEP_NS);
            self.state = self.simulation.step(force, flow, next)?;
            if before.position_m[2] >= 0.0 && self.state.position_m[2] <= 0.0 {
                self.state = self.contact(before, force, flow, next)?;
                event = Event::GroundContact;
                break;
            }
        }
        if event == Event::None && runs_dry {
            self.state.mass_kg = v.dry_mass_kg; // less than a nanosecond's flow remained
            event = Event::PropellantExhausted;
        }
        if event != Event::None {
            // Basilisk is ahead of the event, or holds that last trace of propellant.
            self.simulation = Simulation::new(&v, self.gravity, self.state)?;
        }
        Ok(Advance {
            state: self.state,
            applied_force_n: force,
            saturated: (thrust - asked).abs() > 1e-9 * asked,
            event,
        })
    }

    /// The state at the first nanosecond on or below the ground, by bisection on step length.
    fn contact(
        &self,
        before: State,
        force: [f64; 3],
        flow: f64,
        after_ns: u64,
    ) -> Result<State, Error> {
        let at = |time_ns| {
            Simulation::new(&self.vehicle, self.gravity, before)?.step(force, flow, time_ns)
        };
        let (mut above, mut below) = (before.time_ns, after_ns);
        while below - above > 1 {
            let middle = above + (below - above) / 2;
            if at(middle)?.position_m[2] <= 0.0 {
                below = middle;
            } else {
                above = middle;
            }
        }
        at(below)
    }
}
