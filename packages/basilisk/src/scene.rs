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
    fn scene_air(
        this: *mut c_void,
        site: *const c_char,
        air: *const f64,
        slices: *const f64,
        n_slices: usize,
        plates: *const f64,
        n_plates: usize,
    ) -> i32;
    fn scene_plate(this: *mut c_void, plate: usize, angle: f64) -> i32;
    fn scene_air_load(this: *mut c_void, out: *mut f64) -> i32;
    fn scene_burn(this: *mut c_void, body: *const c_char, flow: f64, now: u64) -> i32;
    fn scene_tank(
        this: *mut c_void,
        body: *const c_char,
        joint: *const c_char,
        kg_per_m: f64,
        bottom: f64,
        top: f64,
    ) -> i32;
    fn scene_pipe(
        this: *mut c_void,
        from: *const c_char,
        to: *const c_char,
        through: *const *const c_char,
        count: usize,
    ) -> i32;
    fn scene_pump(this: *mut c_void, pipe: usize, flow: f64, now: u64, until: u64) -> i32;
    fn scene_rope(
        this: *mut c_void,
        tendon: *const c_char,
        stiffness: f64,
        damping: f64,
        paid: f64,
    ) -> i32;
    fn scene_pay_out(
        this: *mut c_void,
        rope: usize,
        by: f64,
        over: f64,
        gathering: f64,
        slowing: f64,
        now: u64,
    ) -> i32;
    fn scene_cut(this: *mut c_void, rope: usize) -> i32;
    fn scene_rope_state(this: *mut c_void, rope: usize, out: *mut f64) -> i32;
    fn scene_mass(this: *mut c_void, name: *const c_char, out: *mut f64) -> i32;
    fn scene_planet(this: *mut c_void, r: *const f64, v: *const f64, now: u64) -> i32;
    fn scene_latch(this: *mut c_void, name: *const c_char, closed: i32) -> i32;
    fn scene_step(this: *mut c_void, now: u64, until: u64) -> i32;
    fn scene_body(this: *mut c_void, name: *const c_char, out: *mut f64) -> i32;
    fn scene_joint(this: *mut c_void, name: *const c_char, out: *mut f64) -> i32;
    fn scene_totals(this: *mut c_void, out: *mut f64) -> i32;
    fn scene_touch(this: *mut c_void, on: *const c_char, from: *const c_char, out: *mut f64)
    -> i32;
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

/// Air that thins with height, blowing steadily, and the drag of flow straight along the body's axis.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Air {
    /// Where the world's z is zero.
    pub density_kg_m3: f64,
    /// Density falls by a factor e over this height.
    pub scale_height_m: f64,
    pub wind_m_s: [f64; 3],
    /// Drag coefficient times area, for flow straight at the nose (+z) and straight at the tail.
    pub nose_drag_area_m2: f64,
    pub tail_drag_area_m2: f64,
}

/// A piece of a long round body, across its z axis.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Slice {
    pub z_m: f64,
    /// Crossflow drag coefficient times the area seen from the side.
    pub drag_area_m2: f64,
    /// How much the cross-section grows over the slice, going towards the tail.
    pub growth_m2: f64,
}

/// A flat plate on a hinge, as it lies at angle zero.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Plate {
    pub hinge_m: [f64; 3],
    pub axis: [f64; 3],
    /// From the hinge to the middle of its area.
    pub arm_m: [f64; 3],
    pub normal: [f64; 3],
    /// Drag coefficient, face on, times area.
    pub drag_area_m2: f64,
}

/// A point falling round a planet, in axes that do not turn, centred on the planet.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orbit {
    /// The planet's gravitational parameter.
    pub mu_m3_s2: f64,
    pub position_m: [f64; 3],
    pub velocity_m_s: [f64; 3],
}

/// A rope between two bodies, as things stand.
#[cfg_attr(feature = "python", pyo3::pyclass(frozen, get_all))]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Rope {
    /// Between its ends, along its way.
    pub length_m: f64,
    /// How much of it is out. When this is more than the length, it hangs slack.
    pub paid_m: f64,
    pub pull_n: f64,
}

pub struct Scene {
    raw: NonNull<c_void>,
    /// The scene's origin, where that falls round a planet. Basilisk flies it as a craft of its own.
    origin: Option<(Craft, Orbit)>,
    sites: Vec<String>,
    motors: Vec<String>,
    /// How many plates the air pushes on, once there is air.
    plates: Option<usize>,
    /// Bodies that are liquid in a tank.
    tanks: Vec<String>,
    pipes: usize,
    /// When each change of a pipe's flow ends. Steps stop there, so none sees the flow overshoot.
    ramps: Vec<u64>,
    ropes: usize,
    /// A step has failed, so what moved and what did not is unknown.
    broken: bool,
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
            plates: None,
            tanks: Vec::new(),
            pipes: 0,
            ramps: Vec::new(),
            ropes: 0,
            broken: false,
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

    /// Puts air round the body that holds `site`, in that site's axes: z is the body's long axis, towards
    /// its nose. See `cpp/air.h` for the model. Before the first step, once.
    pub fn fly_in(
        &mut self,
        site: &str,
        air: Air,
        slices: &[Slice],
        plates: &[Plate],
    ) -> Result<(), Error> {
        if self.time_ns != 0 || self.plates.is_some() {
            return Err(Error::Invalid("air is set once, before the first step"));
        }
        let [x, y, z] = air.wind_m_s;
        let whole = [
            air.density_kg_m3,
            air.scale_height_m,
            x,
            y,
            z,
            air.nose_drag_area_m2,
            air.tail_drag_area_m2,
        ];
        let cut: Vec<f64> = slices
            .iter()
            .flat_map(|s| [s.z_m, s.drag_area_m2, s.growth_m2])
            .collect();
        let flat: Vec<f64> = plates
            .iter()
            .flat_map(|p| {
                let vectors = [p.hinge_m, p.axis, p.arm_m, p.normal];
                vectors.concat().into_iter().chain([p.drag_area_m2])
            })
            .collect();
        finite(&whole)?;
        finite(&cut)?;
        finite(&flat)?;
        let one = |v: [f64; 3]| (v.iter().map(|x| x * x).sum::<f64>() - 1.0).abs() < 1e-9;
        if air.density_kg_m3 < 0.0
            || air.scale_height_m <= 0.0
            || air.nose_drag_area_m2.min(air.tail_drag_area_m2) < 0.0
            || slices.iter().any(|s| s.drag_area_m2 < 0.0)
            || plates
                .iter()
                .any(|p| p.drag_area_m2 < 0.0 || !one(p.axis) || !one(p.normal))
        {
            return Err(Error::Invalid("the air, or a shape in it, is not physical"));
        }
        let name = c(site)?;
        // SAFETY: `raw` is live until drop; each array holds as many numbers as we say.
        let status = unsafe {
            scene_air(
                self.raw.as_ptr(),
                name.as_ptr(),
                whole.as_ptr(),
                cut.as_ptr(),
                slices.len(),
                flat.as_ptr(),
                plates.len(),
            )
        };
        Self::check(status, site)?;
        self.plates = Some(plates.len());
        Ok(())
    }

    /// Turns a plate in the air to an angle about its hinge. It is there at once: how fast a real one
    /// moves is the caller's business.
    pub fn set_plate(&mut self, plate: usize, angle_rad: f64) -> Result<(), Error> {
        finite(&[angle_rad])?;
        if self.plates.is_none_or(|n| plate >= n) {
            return Err(Error::Invalid("there is no such plate"));
        }
        // SAFETY: `raw` is live until drop, and the plate exists.
        Self::check(
            unsafe { scene_plate(self.raw.as_ptr(), plate, angle_rad) },
            "",
        )
    }

    /// The air's force and torque now, at the site and in its axes.
    pub fn air_load(&self) -> Result<([f64; 3], [f64; 3]), Error> {
        if self.plates.is_none() {
            return Err(Error::Invalid("there is no air"));
        }
        let mut o = [0.0; 6];
        // SAFETY: as above, and `o` holds the 6 doubles written.
        Self::check(
            unsafe { scene_air_load(self.raw.as_ptr(), o.as_mut_ptr()) },
            "",
        )?;
        Ok(([o[0], o[1], o[2]], [o[3], o[4], o[5]]))
    }

    /// How fast a body loses mass from here on. Inertia falls in step with mass.
    pub fn burn(&mut self, body: &str, flow_kg_s: f64) -> Result<(), Error> {
        if !(flow_kg_s.is_finite() && flow_kg_s >= 0.0) {
            return Err(Error::Invalid("the flow must be zero or more"));
        }
        let name = c(body)?;
        // SAFETY: `raw` is live until drop; the name outlives the call.
        let status =
            unsafe { scene_burn(self.raw.as_ptr(), name.as_ptr(), flow_kg_s, self.time_ns) };
        Self::check(status, body)
    }

    /// Makes a body the liquid in an upright tank with flat ends. `joint` must slide it along the tank, with
    /// limits, and read the height of its middle on the scale of `bottom_m` and `top_m`. Between the ends it
    /// drifts freely, all together. At either end it rests as a flat layer, `kg_per_m` to each metre of depth,
    /// so its middle moves as mass comes and goes. Before the first step.
    pub fn hold_in_tank(
        &mut self,
        body: &str,
        joint: &str,
        kg_per_m: f64,
        bottom_m: f64,
        top_m: f64,
    ) -> Result<(), Error> {
        if self.time_ns != 0 || self.tanks.iter().any(|b| b == body) {
            return Err(Error::Invalid("a tank is set once, before the first step"));
        }
        finite(&[kg_per_m, bottom_m, top_m])?;
        if kg_per_m <= 0.0 || top_m <= bottom_m {
            return Err(Error::Invalid("the tank holds nothing"));
        }
        if self.mass(body)? >= kg_per_m * (top_m - bottom_m) {
            return Err(Error::Invalid("the tank is too small for its liquid"));
        }
        let (b, j) = (c(body)?, c(joint)?);
        // SAFETY: `raw` is live until drop; the names outlive the call.
        let status = unsafe {
            scene_tank(
                self.raw.as_ptr(),
                b.as_ptr(),
                j.as_ptr(),
                kg_per_m,
                bottom_m,
                top_m,
            )
        };
        Self::check(status, joint)?;
        self.tanks.push(body.into());
        Ok(())
    }

    /// Lays a pipe from one body to another, through sites in order, and gives its number. The first site
    /// feels the push of the liquid as it starts, stops and turns. Before the first step.
    pub fn pipe(&mut self, from: &str, to: &str, through: &[&str]) -> Result<usize, Error> {
        if self.time_ns != 0 {
            return Err(Error::Invalid("pipes are laid before the first step"));
        }
        if through.is_empty() || from == to {
            return Err(Error::Invalid(
                "a pipe goes from one body to another, through a site",
            ));
        }
        let (a, b) = (c(from)?, c(to)?);
        let names = through
            .iter()
            .map(|s| c(s))
            .collect::<Result<Vec<_>, _>>()?;
        let at: Vec<_> = names.iter().map(|n| n.as_ptr()).collect();
        // SAFETY: `raw` is live until drop; the names outlive the call, and `at` holds as many as we say.
        let status = unsafe {
            scene_pipe(
                self.raw.as_ptr(),
                a.as_ptr(),
                b.as_ptr(),
                at.as_ptr(),
                at.len(),
            )
        };
        Self::check(status, "an end of the pipe")?;
        self.pipes += 1;
        self.ramps.push(0);
        Ok(self.pipes - 1)
    }

    /// Brings a pipe's flow to `flow_kg_s` evenly over a time. A change from or to a flow in no time at all
    /// leaves out the jolt.
    pub fn pump(&mut self, pipe: usize, flow_kg_s: f64, over_ns: u64) -> Result<(), Error> {
        if !(flow_kg_s.is_finite() && flow_kg_s >= 0.0) {
            return Err(Error::Invalid("the flow must be zero or more"));
        }
        if pipe >= self.pipes {
            return Err(Error::Invalid("no such pipe"));
        }
        let now = self.time_ns;
        let Some(until) = now.checked_add(over_ns) else {
            return Err(Error::Invalid("the flow would settle after the clock ends"));
        };
        // SAFETY: `raw` is live until drop, and the pipe exists.
        let status = unsafe { scene_pump(self.raw.as_ptr(), pipe, flow_kg_s, now, until) };
        Self::check(status, "")?;
        self.ramps[pipe] = until;
        Ok(())
    }

    /// Makes one of the model's tendons a rope of which `paid_m` is out, and gives its number. It pulls and
    /// never pushes. `stiffness_n` and `damping_n_s` are those of a metre of it. Before the first step.
    /// `potential_j` does not know of its stretch.
    pub fn rope(
        &mut self,
        tendon: &str,
        stiffness_n: f64,
        damping_n_s: f64,
        paid_m: f64,
    ) -> Result<usize, Error> {
        if self.time_ns != 0 {
            return Err(Error::Invalid("ropes are tied before the first step"));
        }
        finite(&[stiffness_n, damping_n_s, paid_m])?;
        if stiffness_n <= 0.0 || damping_n_s < 0.0 || paid_m <= 0.0 {
            return Err(Error::Invalid("the rope is not physical"));
        }
        let name = c(tendon)?;
        // SAFETY: `raw` is live until drop; the name outlives the call.
        let status = unsafe {
            scene_rope(
                self.raw.as_ptr(),
                name.as_ptr(),
                stiffness_n,
                damping_n_s,
                paid_m,
            )
        };
        Self::check(status, tendon)?;
        self.ropes += 1;
        Ok(self.ropes - 1)
    }

    fn is_rope(&self, rope: usize) -> Result<(), Error> {
        if rope < self.ropes {
            Ok(())
        } else {
            Err(Error::Invalid("no such rope"))
        }
    }

    /// Pays out `by_m` more from now, over `over_ns`: gathering speed evenly over the first `gathering_ns`, then
    /// at an even rate, and slowing evenly to a stop over the last `slowing_ns`.
    pub fn pay_out(
        &mut self,
        rope: usize,
        by_m: f64,
        over_ns: u64,
        gathering_ns: u64,
        slowing_ns: u64,
    ) -> Result<(), Error> {
        self.is_rope(rope)?;
        if !(by_m.is_finite() && by_m > 0.0)
            || over_ns == 0
            || gathering_ns.saturating_add(slowing_ns) > over_ns
        {
            return Err(Error::Invalid("a rope is paid out, over some time"));
        }
        let s = |ns: u64| ns as f64 * 1e-9;
        // SAFETY: `raw` is live until drop, and the rope exists.
        let status = unsafe {
            scene_pay_out(
                self.raw.as_ptr(),
                rope,
                by_m,
                s(over_ns),
                s(gathering_ns),
                s(slowing_ns),
                self.time_ns,
            )
        };
        Self::check(status, "")
    }

    /// From here on the rope is not there.
    pub fn cut(&mut self, rope: usize) -> Result<(), Error> {
        self.is_rope(rope)?;
        // SAFETY: as above.
        Self::check(unsafe { scene_cut(self.raw.as_ptr(), rope) }, "")
    }

    pub fn rope_state(&self, rope: usize) -> Result<Rope, Error> {
        self.is_rope(rope)?;
        let mut o = [0.0; 3];
        // SAFETY: as above, and `o` holds the 3 doubles written.
        Self::check(
            unsafe { scene_rope_state(self.raw.as_ptr(), rope, o.as_mut_ptr()) },
            "",
        )?;
        finite(&o).map_err(|_| Error::Basilisk)?;
        Ok(Rope {
            length_m: o[0],
            paid_m: o[1],
            pull_n: o[2],
        })
    }

    /// A body's own mass now, without those of the bodies it carries.
    pub fn mass(&self, name: &str) -> Result<f64, Error> {
        let c_name = c(name)?;
        let mut out = 0.0;
        // SAFETY: as above.
        let status = unsafe { scene_mass(self.raw.as_ptr(), c_name.as_ptr(), &mut out) };
        Self::check(status, name)?;
        Ok(out)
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

    /// If this fails, the scene cannot be used to advance again: part of it may have moved.
    pub fn advance(&mut self, until_ns: u64) -> Result<(), Error> {
        if self.broken {
            return Err(Error::Invalid("an earlier step failed"));
        }
        if until_ns <= self.time_ns {
            return Err(Error::NotInFuture);
        }
        self.broken = true;
        self.go(until_ns)?;
        self.broken = false;
        Ok(())
    }

    fn go(&mut self, until_ns: u64) -> Result<(), Error> {
        while self.time_ns < until_ns {
            let now_ns = self.time_ns;
            let ramps = self.ramps.iter().filter(|&&end| end > now_ns);
            let end = ramps.min().map_or(until_ns, |&end| end.min(until_ns));
            self.time_ns = end.min(now_ns + self.step_ns);
            // SAFETY: `raw` is live until drop.
            Self::check(
                unsafe { scene_step(self.raw.as_ptr(), now_ns, self.time_ns) },
                "",
            )?;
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

    /// What one body feels where another touches it: the net force in world axes, and the sum of the forces
    /// that press the two together. Bodies that either of them carries are not counted.
    pub fn touch(&self, on: &str, by: &str) -> Result<([f64; 3], f64), Error> {
        let (a, b) = (c(on)?, c(by)?);
        let mut o = [0.0; 4];
        // SAFETY: as above, and `o` holds the 4 doubles written.
        let status =
            unsafe { scene_touch(self.raw.as_ptr(), a.as_ptr(), b.as_ptr(), o.as_mut_ptr()) };
        Self::check(status, &format!("{on} or {by}"))?;
        finite(&o).map_err(|_| Error::Basilisk)?;
        Ok(([o[0], o[1], o[2]], o[3]))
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
