//! One Basilisk spacecraft: a rigid body with a tank, under forces, torques and gravity.

use std::{ffi::c_void, ptr::NonNull};

use crate::{Error, LIFECYCLE};

unsafe extern "C" {
    fn craft_new(
        dry: f64,
        propellant: f64,
        inertia: *const f64,
        r: *const f64,
        v: *const f64,
        sigma: *const f64,
        omega: *const f64,
        g: *const f64,
        mu: f64,
    ) -> *mut c_void;
    fn craft_step(
        this: *mut c_void,
        force_n: *const f64,
        force_b: *const f64,
        torque_b: *const f64,
        flow: f64,
        until: u64,
        out: *mut f64,
    ) -> i32;
    fn craft_free(this: *mut c_void);
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Gravity {
    /// The same everywhere, m/s^2.
    Uniform([f64; 3]),
    /// A point mass at the origin, by its gravitational parameter in m^3/s^2.
    Planet(f64),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CraftState {
    pub time_ns: u64,
    pub position_m: [f64; 3],
    pub velocity_m_s: [f64; 3],
    pub mass_kg: f64,
    /// Attitude of the body in the world, as modified Rodrigues parameters.
    pub sigma: [f64; 3],
    /// Turn rate in body axes.
    pub omega_rad_s: [f64; 3],
}

/// What acts on the craft over a step. `world` and `body` say whose axes a force is along.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Push {
    pub force_world_n: [f64; 3],
    pub force_body_n: [f64; 3],
    pub torque_body_n_m: [f64; 3],
    pub flow_kg_s: f64,
}

/// A simulation counts time from the state it was made with.
pub struct Craft {
    raw: NonNull<c_void>,
    start_ns: u64,
}

impl Craft {
    /// `inertia_kg_m2` is symmetric, about the centre of mass, and does not change as propellant burns.
    pub fn new(
        dry_mass_kg: f64,
        inertia_kg_m2: [[f64; 3]; 3],
        gravity: Gravity,
        start: CraftState,
    ) -> Result<Self, Error> {
        let (g, mu) = match gravity {
            Gravity::Uniform(g) => (g, 0.0),
            Gravity::Planet(mu) => ([0.0; 3], mu),
        };
        let positive = |x: f64| x.is_finite() && x > 0.0;
        let values = [
            start.position_m,
            start.velocity_m_s,
            start.sigma,
            start.omega_rad_s,
            g,
        ];
        let physical = values.as_flattened().iter().all(|x| x.is_finite())
            && positive(dry_mass_kg)
            && start.mass_kg.is_finite()
            && start.mass_kg >= dry_mass_kg
            && (positive(mu) || (mu == 0.0 && g != [0.0; 3]))
            && (0..3).all(|i| positive(inertia_kg_m2[i][i]));
        if !physical {
            return Err(Error::Invalid("the craft or its state is not physical"));
        }
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: each array holds the doubles the shim reads, only during the call.
        let raw = unsafe {
            craft_new(
                dry_mass_kg,
                start.mass_kg - dry_mass_kg,
                inertia_kg_m2.as_flattened().as_ptr(),
                start.position_m.as_ptr(),
                start.velocity_m_s.as_ptr(),
                start.sigma.as_ptr(),
                start.omega_rad_s.as_ptr(),
                g.as_ptr(),
                mu,
            )
        };
        Ok(Self {
            raw: NonNull::new(raw).ok_or(Error::Basilisk)?,
            start_ns: start.time_ns,
        })
    }

    /// One integration step to `until_ns`, holding `push`.
    pub fn step(&mut self, push: &Push, until_ns: u64) -> Result<CraftState, Error> {
        let elapsed = until_ns
            .checked_sub(self.start_ns)
            .ok_or(Error::NotInFuture)?;
        let mut out = [0.0; 13];
        // SAFETY: `raw` is live until drop, inputs hold three doubles and `out` the 13 written.
        let status = unsafe {
            craft_step(
                self.raw.as_ptr(),
                push.force_world_n.as_ptr(),
                push.force_body_n.as_ptr(),
                push.torque_body_n_m.as_ptr(),
                push.flow_kg_s,
                elapsed,
                out.as_mut_ptr(),
            )
        };
        if status != 0 || out.iter().any(|x| !x.is_finite()) {
            return Err(Error::Basilisk);
        }
        let three = |i: usize| [out[i], out[i + 1], out[i + 2]];
        Ok(CraftState {
            time_ns: until_ns,
            position_m: three(0),
            velocity_m_s: three(3),
            mass_kg: out[6],
            sigma: three(7),
            omega_rad_s: three(10),
        })
    }
}

impl Drop for Craft {
    fn drop(&mut self) {
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: made by craft_new and freed only here.
        unsafe { craft_free(self.raw.as_ptr()) }
    }
}
