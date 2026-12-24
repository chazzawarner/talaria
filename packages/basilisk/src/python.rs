//! Python binding. `python/talaria_basilisk` wraps it in Talaria's own types.

use pyo3::{exceptions::PyValueError, prelude::*};

use crate::{
    BASILISK_COMMIT, Body, Error, Event, MAX_STEP_NS, PointMass, Scene, State, Totals, Vehicle,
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

    fn latch(&mut self, name: &str, closed: bool) -> PyResult<()> {
        Ok(self.0.latch(name, closed)?)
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

    fn totals(&self) -> PyResult<Totals> {
        Ok(self.0.totals()?)
    }
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Lander>()?;
    m.add_class::<PyScene>()?;
    m.add_class::<Body>()?;
    m.add_class::<Totals>()?;
    m.add("BASILISK_COMMIT", BASILISK_COMMIT)?;
    m.add("MAX_STEP_NS", MAX_STEP_NS)
}
