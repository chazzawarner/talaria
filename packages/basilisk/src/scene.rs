//! Bodies that touch: Basilisk's MuJoCo layer.

use std::{
    ffi::{CString, c_char, c_void},
    ptr::NonNull,
};

use crate::{Craft, CraftState, Error, Gravity, LIFECYCLE, MAX_STEP_NS, Push};

unsafe extern "C" {
    fn scene_new(
        xml: *const c_char,
        gravity: *const f64,
        mu: f64,
        sites: *const *const c_char,
        count: usize,
        joints: *const *const c_char,
        motors: usize,
    ) -> *mut c_void;
    fn scene_drive(this: *mut c_void, motor: usize, effort: f64, now: u64) -> i32;
    fn scene_set_velocity(
        this: *mut c_void,
        body: *const c_char,
        v: *const f64,
        w: *const f64,
    ) -> i32;
    fn scene_push(
        this: *mut c_void,
        thruster: usize,
        force: *const f64,
        torque: *const f64,
        now: u64,
    ) -> i32;
    fn scene_planet(this: *mut c_void, r: *const f64, v: *const f64, now: u64) -> i32;
    fn scene_latch(this: *mut c_void, name: *const c_char, closed: i32) -> i32;
    fn scene_step(this: *mut c_void, until: u64) -> i32;
    fn scene_body(this: *mut c_void, name: *const c_char, out: *mut f64) -> i32;
    fn scene_joint(this: *mut c_void, name: *const c_char, out: *mut f64) -> i32;
    fn scene_totals(this: *mut c_void, out: *mut f64) -> i32;
    fn scene_free(this: *mut c_void);
}

#[cfg_attr(feature = "python", pyo3::pyclass(frozen, get_all))]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Body {
    pub position_m: [f64; 3],
    /// Body to world, scalar first.
    pub quaternion: [f64; 4],
    pub velocity_m_s: [f64; 3],
    /// In body axes.
    pub omega_rad_s: [f64; 3],
}

/// Sums over everything that moves.
#[cfg_attr(feature = "python", pyo3::pyclass(frozen, get_all))]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Totals {
    pub mass_kg: f64,
    pub centre_of_mass_m: [f64; 3],
    pub momentum_n_s: [f64; 3],
    /// About the world origin.
    pub angular_momentum_n_m_s: [f64; 3],
    pub kinetic_j: f64,
    /// Gravity and springs. Contact is not a spring here: its energy is not counted.
    pub potential_j: f64,
    pub contacts: usize,
    /// Net contact force in world axes, on the second body of each touching pair.
    pub contact_force_n: [f64; 3],
    /// Sum of the forces pressing surfaces together.
    pub normal_force_n: f64,
    /// Net force of the closed latches in world axes, on the first body of each. Two latched bodies
    /// may also touch, and then only this and the contact force together pass between them.
    pub latch_force_n: [f64; 3],
}

/// A point falling round a planet, in axes that do not turn, centred on the planet.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orbit {
    /// The planet's gravitational parameter.
    pub mu_m3_s2: f64,
    pub position_m: [f64; 3],
    pub velocity_m_s: [f64; 3],
}

pub struct Scene {
    raw: NonNull<c_void>,
    /// The scene's origin, where that falls round a planet. Basilisk flies it as a craft of its own.
    origin: Option<(Craft, Orbit)>,
    sites: Vec<String>,
    motors: Vec<String>,
    step_ns: u64,
    time_ns: u64,
}

fn c(name: &str) -> Result<CString, Error> {
    CString::new(name).map_err(|_| Error::Invalid("a name or model holds a zero byte"))
}

fn finite(values: &[f64]) -> Result<(), Error> {
    if values.iter().all(|x| x.is_finite()) {
        Ok(())
    } else {
        Err(Error::Invalid("not finite"))
    }
}

impl Scene {
    /// `model` is MuJoCo's XML. Its gravity and integrator are ignored: gravity is given here and
    /// Basilisk's fourth-order Runge-Kutta takes the steps, `step_ns` long. `sites` are the places in
    /// the model that `push` acts on. Starts at time zero.
    pub fn new(
        model: &str,
        gravity_m_s2: [f64; 3],
        step_ns: u64,
        sites: &[&str],
    ) -> Result<Self, Error> {
        finite(&gravity_m_s2)?;
        Self::build(model, gravity_m_s2, None, step_ns, sites, &[])
    }

    /// The same, in orbit. The scene's origin falls round the planet from where `orbit` puts it, and
    /// its axes stay parallel to the planet's. What is left of gravity is how it differs from the
    /// origin's, worked out for each body at its own centre of mass. Positions stay small, so contact
    /// keeps its precision. `motors` are the joints that `drive` acts on.
    pub fn in_orbit(
        model: &str,
        orbit: Orbit,
        step_ns: u64,
        sites: &[&str],
        motors: &[&str],
    ) -> Result<Self, Error> {
        if step_ns > MAX_STEP_NS {
            return Err(Error::Invalid("the step is too long for an orbit"));
        }
        let start = CraftState {
            time_ns: 0,
            position_m: orbit.position_m,
            velocity_m_s: orbit.velocity_m_s,
            mass_kg: 1.0,
            sigma: [0.0; 3],
            omega_rad_s: [0.0; 3],
        };
        let round = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]];
        let craft = Craft::new(1.0, round, Gravity::Planet(orbit.mu_m3_s2), start)?;
        let mut scene = Self::build(
            model,
            [0.0; 3],
            Some((craft, orbit)),
            step_ns,
            sites,
            motors,
        )?;
        scene.place_planet()?;
        Ok(scene)
    }

    fn build(
        model: &str,
        gravity_m_s2: [f64; 3],
        origin: Option<(Craft, Orbit)>,
        step_ns: u64,
        sites: &[&str],
        motors: &[&str],
    ) -> Result<Self, Error> {
        if step_ns == 0 {
            return Err(Error::Invalid("the step must be longer than zero"));
        }
        let model = c(model)?;
        let names = |of: &[&str]| of.iter().map(|s| c(s)).collect::<Result<Vec<_>, _>>();
        let (sites_c, motors_c) = (names(sites)?, names(motors)?);
        let pointers = |of: &[CString]| of.iter().map(|n| n.as_ptr()).collect::<Vec<_>>();
        let (at, on) = (pointers(&sites_c), pointers(&motors_c));
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: strings end in zero and outlive the call; `at` and `on` hold as many as we say.
        let raw = unsafe {
            scene_new(
                model.as_ptr(),
                gravity_m_s2.as_ptr(),
                origin.as_ref().map_or(0.0, |(_, o)| o.mu_m3_s2),
                at.as_ptr(),
                at.len(),
                on.as_ptr(),
                on.len(),
            )
        };
        Ok(Self {
            raw: NonNull::new(raw).ok_or(Error::Basilisk)?,
            origin,
            sites: sites.iter().map(|s| s.to_string()).collect(),
            motors: motors.iter().map(|s| s.to_string()).collect(),
            step_ns,
            time_ns: 0,
        })
    }

    /// Where the scene's origin has fallen to, if it is in orbit.
    pub fn origin(&self) -> Option<Orbit> {
        self.origin.as_ref().map(|(_, o)| *o)
    }

    fn place_planet(&mut self) -> Result<(), Error> {
        let Some((_, o)) = &self.origin else {
            return Ok(());
        };
        let (r, v) = (o.position_m.map(|x| -x), o.velocity_m_s.map(|x| -x));
        // SAFETY: `raw` is live until drop; the arrays outlive the call.
        let status =
            unsafe { scene_planet(self.raw.as_ptr(), r.as_ptr(), v.as_ptr(), self.time_ns) };
        Self::check(status, "")
    }

    fn check(status: i32, name: &str) -> Result<(), Error> {
        match status {
            0 => Ok(()),
            2 => Err(Error::NoSuchName(name.into())),
            _ => Err(Error::Basilisk),
        }
    }

    pub fn time_ns(&self) -> u64 {
        self.time_ns
    }

    /// Starting velocity in world axes and turn rate in body axes, for a body that moves freely.
    pub fn set_velocity(
        &mut self,
        body: &str,
        velocity_m_s: [f64; 3],
        omega_rad_s: [f64; 3],
    ) -> Result<(), Error> {
        if self.time_ns != 0 {
            return Err(Error::Invalid("velocities are set before the first step"));
        }
        finite(&velocity_m_s)?;
        finite(&omega_rad_s)?;
        let name = c(body)?;
        // SAFETY: `raw` is live until drop; the arguments outlive the call.
        let status = unsafe {
            scene_set_velocity(
                self.raw.as_ptr(),
                name.as_ptr(),
                velocity_m_s.as_ptr(),
                omega_rad_s.as_ptr(),
            )
        };
        Self::check(status, body)
    }

    /// Sets the force and torque at a site, in the site's axes, until the next call.
    pub fn push(
        &mut self,
        site: &str,
        force_n: [f64; 3],
        torque_n_m: [f64; 3],
    ) -> Result<(), Error> {
        finite(&force_n)?;
        finite(&torque_n_m)?;
        let i = self
            .sites
            .iter()
            .position(|s| s == site)
            .ok_or_else(|| Error::NoSuchName(site.into()))?;
        // SAFETY: as above, and `i` is one of the thrusters made with the scene.
        let status = unsafe {
            scene_push(
                self.raw.as_ptr(),
                i,
                force_n.as_ptr(),
                torque_n_m.as_ptr(),
                self.time_ns,
            )
        };
        Self::check(status, site)
    }

    /// Sets a motor's force along its sliding joint, or torque about its hinge, until the next call. The
    /// body that carries the joint feels the opposite.
    pub fn drive(&mut self, joint: &str, effort: f64) -> Result<(), Error> {
        finite(&[effort])?;
        let i = self
            .motors
            .iter()
            .position(|s| s == joint)
            .ok_or_else(|| Error::NoSuchName(joint.into()))?;
        // SAFETY: `raw` is live until drop, and `i` is one of the motors made with the scene.
        let status = unsafe { scene_drive(self.raw.as_ptr(), i, effort, self.time_ns) };
        Self::check(status, joint)
    }

    /// Closes or opens one of the model's welds. Closing holds the bodies as they are now.
    pub fn latch(&mut self, name: &str, closed: bool) -> Result<(), Error> {
        let c_name = c(name)?;
        // SAFETY: as above.
        let status = unsafe { scene_latch(self.raw.as_ptr(), c_name.as_ptr(), closed.into()) };
        Self::check(status, name)
    }

    /// Change how long the steps are from here on: long in free flight, short near contact.
    pub fn set_step(&mut self, step_ns: u64) -> Result<(), Error> {
        if step_ns == 0 || (self.origin.is_some() && step_ns > MAX_STEP_NS) {
            return Err(Error::Invalid("step"));
        }
        self.step_ns = step_ns;
        Ok(())
    }

    pub fn advance(&mut self, until_ns: u64) -> Result<(), Error> {
        if until_ns <= self.time_ns {
            return Err(Error::NotInFuture);
        }
        while self.time_ns < until_ns {
            self.time_ns = until_ns.min(self.time_ns + self.step_ns);
            // SAFETY: `raw` is live until drop.
            Self::check(unsafe { scene_step(self.raw.as_ptr(), self.time_ns) }, "")?;
            if let Some((craft, orbit)) = &mut self.origin {
                let at = craft.step(&Push::default(), self.time_ns)?;
                orbit.position_m = at.position_m;
                orbit.velocity_m_s = at.velocity_m_s;
                self.place_planet()?;
            }
        }
        Ok(())
    }

    pub fn body(&self, name: &str) -> Result<Body, Error> {
        let c_name = c(name)?;
        let mut o = [0.0; 13];
        // SAFETY: as above, and `o` holds the 13 doubles written.
        let status = unsafe { scene_body(self.raw.as_ptr(), c_name.as_ptr(), o.as_mut_ptr()) };
        Self::check(status, name)?;
        finite(&o).map_err(|_| Error::Basilisk)?;
        Ok(Body {
            position_m: [o[0], o[1], o[2]],
            quaternion: [o[3], o[4], o[5], o[6]],
            velocity_m_s: [o[7], o[8], o[9]],
            omega_rad_s: [o[10], o[11], o[12]],
        })
    }

    /// Travel of a sliding or hinged joint from where the model draws it.
    pub fn joint(&self, name: &str) -> Result<f64, Error> {
        let c_name = c(name)?;
        let mut out = 0.0;
        // SAFETY: as above.
        let status = unsafe { scene_joint(self.raw.as_ptr(), c_name.as_ptr(), &mut out) };
        Self::check(status, name)?;
        Ok(out)
    }

    pub fn totals(&self) -> Result<Totals, Error> {
        let mut o = [0.0; 20];
        // SAFETY: as above, and `o` holds the 20 doubles written.
        Self::check(
            unsafe { scene_totals(self.raw.as_ptr(), o.as_mut_ptr()) },
            "",
        )?;
        finite(&o).map_err(|_| Error::Basilisk)?;
        let three = |i: usize| [o[i], o[i + 1], o[i + 2]];
        Ok(Totals {
            mass_kg: o[0],
            centre_of_mass_m: three(1),
            momentum_n_s: three(4),
            angular_momentum_n_m_s: three(7),
            kinetic_j: o[10],
            potential_j: o[11],
            contacts: o[12] as usize,
            contact_force_n: three(13),
            normal_force_n: o[16],
            latch_force_n: three(17),
        })
    }
}

impl Drop for Scene {
    fn drop(&mut self) {
        let _guard = LIFECYCLE.lock().unwrap_or_else(|e| e.into_inner());
        // SAFETY: made by scene_new and freed only here.
        unsafe { scene_free(self.raw.as_ptr()) }
    }
}
