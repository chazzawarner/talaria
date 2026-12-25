//! Python binding. `python/talaria_basilisk` wraps it in Talaria's own types.

use pyo3::{exceptions::PyValueError, prelude::*};

use crate::{
    Air, BASILISK_COMMIT, Body, Craft, CraftState, Error, Event, Gravity, MAX_STEP_NS, Orbit,
    Plate, PointMass, Push, Rope, Scene, Slice, State, Totals, Vehicle,
};

impl From<Error> for PyErr {
    fn from(error: Error) -> Self {
        match error {
            Error::Basilisk => pyo3::exceptions::PyRuntimeError::new_err(error.to_string()),
            _ => PyValueError::new_err(error.to_string()),
        }
    }
}

type Stepped = (u64, [f64; 3], [f64; 3], f64, [f64; 3], bool, &'static str);

#[pyclass(unsendable)]
struct Lander(PointMass);

#[pymethods]
impl Lander {
    #[new]
    #[pyo3(signature = (*, dry_mass_kg, min_thrust_n, max_thrust_n, isp_s, thrust_scale,
        gravity_m_s2, time_ns, position_m, velocity_m_s, mass_kg))]
    #[allow(clippy::too_many_arguments)] // all named on the Python side
    fn new(
        dry_mass_kg: f64,
        min_thrust_n: f64,
        max_thrust_n: f64,
        isp_s: f64,
        thrust_scale: f64,
        gravity_m_s2: [f64; 3],
        time_ns: u64,
        position_m: [f64; 3],
        velocity_m_s: [f64; 3],
        mass_kg: f64,
    ) -> PyResult<Self> {
        let vehicle = Vehicle {
            dry_mass_kg,
            min_thrust_n,
            max_thrust_n,
            isp_s,
            thrust_scale,
        };
        let state = State {
            time_ns,
            position_m,
            velocity_m_s,
            mass_kg,
        };
        Ok(Self(PointMass::new(vehicle, gravity_m_s2, state)?))
    }

    fn advance(&mut self, force_n: [f64; 3], until_ns: u64) -> PyResult<Stepped> {
        let a = self.0.advance(force_n, until_ns)?;
        let event = match a.event {
            Event::None => "none",
            Event::GroundContact => "ground_contact",
            Event::PropellantExhausted => "propellant_exhausted",
        };
        let s = a.state;
        Ok((
            s.time_ns,
            s.position_m,
            s.velocity_m_s,
            s.mass_kg,
            a.applied_force_n,
            a.saturated,
            event,
        ))
    }
}

type Flown = (u64, [f64; 3], [f64; 3], f64, [f64; 3], [f64; 3]);

#[pyclass(unsendable, name = "Craft")]
struct PyCraft(Craft);

#[pymethods]
impl PyCraft {
    #[new]
    #[pyo3(signature = (*, dry_mass_kg, inertia_kg_m2, gravity_m_s2, planet_mu_m3_s2, time_ns,
        position_m, velocity_m_s, mass_kg, sigma, omega_rad_s))]
    #[allow(clippy::too_many_arguments)] // all named on the Python side
    fn new(
        dry_mass_kg: f64,
        inertia_kg_m2: [f64; 3],
        gravity_m_s2: Option<[f64; 3]>,
        planet_mu_m3_s2: Option<f64>,
        time_ns: u64,
        position_m: [f64; 3],
        velocity_m_s: [f64; 3],
        mass_kg: f64,
        sigma: [f64; 3],
        omega_rad_s: [f64; 3],
    ) -> PyResult<Self> {
        let gravity = match (gravity_m_s2, planet_mu_m3_s2) {
            (Some(g), None) => Gravity::Uniform(g),
            (None, Some(mu)) => Gravity::Planet(mu),
            _ => return Err(PyValueError::new_err("give uniform gravity or a planet")),
        };
        let [x, y, z] = inertia_kg_m2;
        let inertia = [[x, 0.0, 0.0], [0.0, y, 0.0], [0.0, 0.0, z]];
        let start = CraftState {
            time_ns,
            position_m,
            velocity_m_s,
            mass_kg,
            sigma,
            omega_rad_s,
        };
        Ok(Self(Craft::new(dry_mass_kg, inertia, gravity, start)?))
    }

    /// One integration step.
    fn step(
        &mut self,
        force_body_n: [f64; 3],
        torque_body_n_m: [f64; 3],
        flow_kg_s: f64,
        until_ns: u64,
    ) -> PyResult<Flown> {
        let push = Push {
            force_body_n,
            torque_body_n_m,
            flow_kg_s,
            ..Push::default()
        };
        let s = self.0.step(&push, until_ns)?;
        Ok((
            s.time_ns,
            s.position_m,
            s.velocity_m_s,
            s.mass_kg,
            s.sigma,
            s.omega_rad_s,
        ))
    }
}

type PlateRow = ([f64; 3], [f64; 3], [f64; 3], [f64; 3], f64);

#[pyclass(unsendable, name = "Scene")]
struct PyScene(Scene);

#[pymethods]
impl PyScene {
    #[new]
    #[pyo3(signature = (model, *, gravity_m_s2, step_ns, sites))]
    fn new(
        model: &str,
        gravity_m_s2: [f64; 3],
        step_ns: u64,
        sites: Vec<String>,
    ) -> PyResult<Self> {
        let sites: Vec<_> = sites.iter().map(String::as_str).collect();
        Ok(Self(Scene::new(model, gravity_m_s2, step_ns, &sites)?))
    }

    /// `orbit` is the planet's gravitational parameter, then the origin's position and velocity.
    #[staticmethod]
    #[pyo3(signature = (model, *, orbit, step_ns, sites, motors))]
    fn in_orbit(
        model: &str,
        orbit: (f64, [f64; 3], [f64; 3]),
        step_ns: u64,
        sites: Vec<String>,
        motors: Vec<String>,
    ) -> PyResult<Self> {
        let sites: Vec<_> = sites.iter().map(String::as_str).collect();
        let motors: Vec<_> = motors.iter().map(String::as_str).collect();
        let (mu_m3_s2, position_m, velocity_m_s) = orbit;
        let orbit = Orbit {
            mu_m3_s2,
            position_m,
            velocity_m_s,
        };
        Ok(Self(Scene::in_orbit(
            model, orbit, step_ns, &sites, &motors,
        )?))
    }

    /// Position and velocity of a falling origin.
    #[getter]
    fn origin(&self) -> Option<([f64; 3], [f64; 3])> {
        self.0.origin().map(|o| (o.position_m, o.velocity_m_s))
    }

    #[getter]
    fn time_ns(&self) -> u64 {
        self.0.time_ns()
    }

    fn set_velocity(
        &mut self,
        body: &str,
        velocity_m_s: [f64; 3],
        omega_rad_s: [f64; 3],
    ) -> PyResult<()> {
        Ok(self.0.set_velocity(body, velocity_m_s, omega_rad_s)?)
    }

    fn push(&mut self, site: &str, force_n: [f64; 3], torque_n_m: [f64; 3]) -> PyResult<()> {
        Ok(self.0.push(site, force_n, torque_n_m)?)
    }

    fn drive(&mut self, joint: &str, effort: f64) -> PyResult<()> {
        Ok(self.0.drive(joint, effort)?)
    }

    /// `air` is density, scale height, wind and the drag areas along the axis from ahead and behind; a
    /// slice is its place along z, drag area and growth; a plate its hinge, axis, arm, normal and drag area.
    fn fly_in(
        &mut self,
        site: &str,
        air: (f64, f64, [f64; 3], f64, f64),
        slices: Vec<[f64; 3]>,
        plates: Vec<PlateRow>,
    ) -> PyResult<()> {
        let (density_kg_m3, scale_height_m, wind_m_s, nose_drag_area_m2, tail_drag_area_m2) = air;
        let air = Air {
            density_kg_m3,
            scale_height_m,
            wind_m_s,
            nose_drag_area_m2,
            tail_drag_area_m2,
        };
        let slice = |[z_m, drag_area_m2, growth_m2]: [f64; 3]| Slice {
            z_m,
            drag_area_m2,
            growth_m2,
        };
        let plate = |(hinge_m, axis, arm_m, normal, drag_area_m2)| Plate {
            hinge_m,
            axis,
            arm_m,
            normal,
            drag_area_m2,
        };
        let slices: Vec<_> = slices.into_iter().map(slice).collect();
        let plates: Vec<_> = plates.into_iter().map(plate).collect();
        Ok(self.0.fly_in(site, air, &slices, &plates)?)
    }

    fn set_plate(&mut self, plate: usize, angle_rad: f64) -> PyResult<()> {
        Ok(self.0.set_plate(plate, angle_rad)?)
    }

    /// Force and torque at the site, in its axes.
    fn air_load(&self) -> PyResult<([f64; 3], [f64; 3])> {
        Ok(self.0.air_load()?)
    }

    fn burn(&mut self, body: &str, flow_kg_s: f64) -> PyResult<()> {
        Ok(self.0.burn(body, flow_kg_s)?)
    }

    fn hold_in_tank(
        &mut self,
        body: &str,
        joint: &str,
        kg_per_m: f64,
        bottom_m: f64,
        top_m: f64,
    ) -> PyResult<()> {
        Ok(self
            .0
            .hold_in_tank(body, joint, kg_per_m, bottom_m, top_m)?)
    }

    fn pipe(&mut self, from: &str, to: &str, through: Vec<String>) -> PyResult<usize> {
        let through: Vec<_> = through.iter().map(String::as_str).collect();
        Ok(self.0.pipe(from, to, &through)?)
    }

    fn pump(&mut self, pipe: usize, flow_kg_s: f64, over_ns: u64) -> PyResult<()> {
        Ok(self.0.pump(pipe, flow_kg_s, over_ns)?)
    }

    fn rope(
        &mut self,
        tendon: &str,
        stiffness_n: f64,
        damping_n_s: f64,
        paid_m: f64,
    ) -> PyResult<usize> {
        Ok(self.0.rope(tendon, stiffness_n, damping_n_s, paid_m)?)
    }

    fn pay_out(
        &mut self,
        rope: usize,
        by_m: f64,
        over_ns: u64,
        gathering_ns: u64,
        slowing_ns: u64,
    ) -> PyResult<()> {
        Ok(self
            .0
            .pay_out(rope, by_m, over_ns, gathering_ns, slowing_ns)?)
    }

    fn cut(&mut self, rope: usize) -> PyResult<()> {
        Ok(self.0.cut(rope)?)
    }

    fn rope_state(&self, rope: usize) -> PyResult<Rope> {
        Ok(self.0.rope_state(rope)?)
    }

    fn mass(&self, name: &str) -> PyResult<f64> {
        Ok(self.0.mass(name)?)
    }

    fn latch(&mut self, name: &str, closed: bool) -> PyResult<()> {
        Ok(self.0.latch(name, closed)?)
    }

    fn set_step(&mut self, step_ns: u64) -> PyResult<()> {
        Ok(self.0.set_step(step_ns)?)
    }

    fn advance(&mut self, until_ns: u64) -> PyResult<()> {
        Ok(self.0.advance(until_ns)?)
    }

    fn body(&self, name: &str) -> PyResult<Body> {
        Ok(self.0.body(name)?)
    }

    fn joint(&self, name: &str) -> PyResult<f64> {
        Ok(self.0.joint(name)?)
    }

    /// The force on one body from another that touches it, in world axes, and how hard they press.
    #[pyo3(signature = (on, *, by))]
    fn touch(&self, on: &str, by: &str) -> PyResult<([f64; 3], f64)> {
        Ok(self.0.touch(on, by)?)
    }

    fn totals(&self) -> PyResult<Totals> {
        Ok(self.0.totals()?)
    }
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Lander>()?;
    m.add_class::<PyCraft>()?;
    m.add_class::<PyScene>()?;
    m.add_class::<Body>()?;
    m.add_class::<Totals>()?;
    m.add_class::<Rope>()?;
    m.add("BASILISK_COMMIT", BASILISK_COMMIT)?;
    m.add("MAX_STEP_NS", MAX_STEP_NS)
}
