//! A point-mass lander on Basilisk's spacecraft dynamics.
//!
//! Basilisk integrates the motion. This crate enforces the engine's limits, and finds the exact
//! nanosecond of ground contact or an empty tank, which Basilisk on its own would step over.

use std::{ffi::c_void, fmt, ptr::NonNull, sync::Mutex};

#[cfg(feature = "python")]
mod python;

pub const STANDARD_GRAVITY_M_S2: f64 = 9.80665;
/// Longest single integration step (Basilisk's fourth-order Runge-Kutta).
pub const MAX_STEP_NS: u64 = 20_000_000;
/// Upstream commit of the vendored source.
pub const BASILISK_COMMIT: &str = "afdd5e70015728428a10919774adaf7e0b59c0c3";

unsafe extern "C" {
    fn lander_new(dry: f64, prop: f64, r: *const f64, v: *const f64, g: *const f64) -> *mut c_void;
    fn lander_step(this: *mut c_void, f: *const f64, flow: f64, until: u64, out: *mut f64) -> i32;
    fn lander_free(this: *mut c_void);
}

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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    /// A vehicle, state, gravity or force that is not physical.
    Invalid(&'static str),
    /// `until_ns` is not later than the current time.
    NotInFuture,
    /// Basilisk raised an error.
    Basilisk,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Self::Invalid(what) => write!(f, "{what}"),
            Self::NotInFuture => write!(f, "until_ns must be in the future"),
            Self::Basilisk => write!(f, "Basilisk failed to take the step"),
        }
    }
}

impl std::error::Error for Error {}

fn norm(v: [f64; 3]) -> f64 {
    v.iter().map(|x| x * x).sum::<f64>().sqrt()
}

/// One Basilisk simulation, counting time from the state it was made with.
struct Simulation {
    raw: NonNull<c_void>,
    start: State,
}

impl Simulation {
    fn new(vehicle: &Vehicle, gravity: [f64; 3], start: State) -> Result<Self, Error> {
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: each array holds three doubles and is only read during the call.
        let raw = unsafe {
            lander_new(
                vehicle.dry_mass_kg,
                start.mass_kg - vehicle.dry_mass_kg,
                start.position_m.as_ptr(),
                start.velocity_m_s.as_ptr(),
                gravity.as_ptr(),
            )
        };
        let raw = NonNull::new(raw).ok_or(Error::Basilisk)?;
        Ok(Self { raw, start })
    }

    /// One integration step to `until_ns`, under constant force and flow.
    fn step(&mut self, force: [f64; 3], flow: f64, until_ns: u64) -> Result<State, Error> {
        let mut out = [0.0; 7];
        let elapsed = until_ns - self.start.time_ns;
        // SAFETY: `raw` is live until drop, `force` holds three doubles and `out` the seven written.
        let status = unsafe {
            lander_step(
                self.raw.as_ptr(),
                force.as_ptr(),
                flow,
                elapsed,
                out.as_mut_ptr(),
            )
        };
        if status != 0 || out.iter().any(|x| !x.is_finite()) {
            return Err(Error::Basilisk);
        }
        Ok(State {
            time_ns: until_ns,
            position_m: [out[0], out[1], out[2]],
            velocity_m_s: [out[3], out[4], out[5]],
            mass_kg: out[6],
        })
    }
}

impl Drop for Simulation {
    fn drop(&mut self) {
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: made by lander_new and freed only here.
        unsafe { lander_free(self.raw.as_ptr()) }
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
        let asked = norm(force_n);
        if !asked.is_finite() {
            return Err(Error::Invalid("the force is not finite"));
        }
        let v = self.vehicle;
        let propellant = self.state.mass_kg - v.dry_mass_kg;
        let running = asked > 0.0 && propellant > 0.0;
        let thrust = if running {
            asked.clamp(v.min_thrust_n, v.max_thrust_n)
        } else {
            0.0
        };
        let force = if running {
            force_n.map(|x| x / asked * thrust * v.thrust_scale)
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
