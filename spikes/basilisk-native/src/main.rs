//! Flies the forces recorded in a run.json through Basilisk and compares the trajectories.

use std::{ffi::c_void, time::Instant};

use serde_json::Value;

const STANDARD_GRAVITY: f64 = 9.80665;

unsafe extern "C" {
    fn lander_new(dry: f64, prop: f64, r: *const f64, v: *const f64, g: *const f64) -> *mut c_void;
    fn lander_step(this: *mut c_void, f: *const f64, flow: f64, until: u64, out: *mut f64) -> i32;
    fn lander_free(this: *mut c_void);
}

struct Lander(*mut c_void);

impl Lander {
    fn new(dry: f64, propellant: f64, r: [f64; 3], v: [f64; 3], g: [f64; 3]) -> Self {
        // SAFETY: the arrays hold three doubles each and are only read during the call.
        let this = unsafe { lander_new(dry, propellant, r.as_ptr(), v.as_ptr(), g.as_ptr()) };
        assert!(!this.is_null(), "Basilisk refused the initial state");
        Self(this)
    }

    fn step(&mut self, force: [f64; 3], flow: f64, until_ns: u64) -> [f64; 7] {
        let mut out = [0.0; 7];
        // SAFETY: self.0 is live until drop; `out` holds the seven doubles written.
        let status =
            unsafe { lander_step(self.0, force.as_ptr(), flow, until_ns, out.as_mut_ptr()) };
        assert_eq!(status, 0, "Basilisk step failed");
        out
    }
}

impl Drop for Lander {
    fn drop(&mut self) {
        // SAFETY: created by lander_new and freed once.
        unsafe { lander_free(self.0) }
    }
}

fn num(v: &Value) -> f64 {
    v.as_f64().expect("number")
}

fn vec3(v: &Value) -> [f64; 3] {
    std::array::from_fn(|i| num(&v[i]))
}

fn main() {
    let path = std::env::args()
        .nth(1)
        .expect("usage: basilisk-native-spike RUN.json");
    let run: Value = serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    let (t, vehicle, truth) = (
        &run["telemetry"],
        &run["vehicle"],
        &run["scenario"]["truth"],
    );
    let scale = num(&truth["thrust_scale"]);
    let exhaust = num(&vehicle["engine"]["isp_s"]) * STANDARD_GRAVITY;
    let mut lander = Lander::new(
        num(&vehicle["dry_mass_kg"]),
        num(&vehicle["initial_propellant_kg"]),
        vec3(&t["position_m"][0]),
        vec3(&t["velocity_m_s"][0]),
        vec3(&truth["gravity_m_s2"]),
    );
    // The last interval may be a partial tick that ends at ground contact, so leave it out.
    let ticks = t["time_s"].as_array().unwrap().len() - 2;
    let (mut dr, mut dv, mut dm) = (0f64, 0f64, 0f64);
    let mut spent = std::time::Duration::ZERO;
    for k in 0..ticks {
        let force = vec3(&t["applied_force_n"][k]);
        let magnitude = force.iter().map(|c| c * c).sum::<f64>().sqrt();
        let until = (num(&t["time_s"][k + 1]) * 1e9).round() as u64;
        let started = Instant::now();
        let s = lander.step(force, magnitude / scale / exhaust, until);
        spent += started.elapsed();
        let (r, v) = (
            vec3(&t["position_m"][k + 1]),
            vec3(&t["velocity_m_s"][k + 1]),
        );
        for i in 0..3 {
            dr = dr.max((s[i] - r[i]).abs());
            dv = dv.max((s[3 + i] - v[i]).abs());
        }
        dm = dm.max((s[6] - num(&t["mass_kg"][k + 1])).abs());
    }
    println!(
        "{ticks} ticks: position {dr:.1e} m, velocity {dv:.1e} m/s, mass {dm:.1e} kg; {:.2} us per tick",
        spent.as_secs_f64() * 1e6 / ticks as f64
    );
}
