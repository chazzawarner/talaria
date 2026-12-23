//! Drops a lander onto its feet through Basilisk's MuJoCo scene and checks it by hand calculation.

use std::{
    ffi::{CString, c_char, c_void},
    time::Instant,
};

unsafe extern "C" {
    fn scene_new(xml: *const c_char, gravity_z: f64) -> *mut c_void;
    fn scene_step(this: *mut c_void, until: u64, out: *mut f64) -> i32;
    fn scene_free(this: *mut c_void);
}

const STEP_NS: u64 = 1_000_000;
const STEPS: u64 = 10_000;
const MASS_KG: f64 = 1000.0;
const GRAVITY_M_S2: f64 = 3.711;
const START_M: f64 = 3.0;
/// Hub height with the feet just touching.
const TOUCH_M: f64 = 1.5;

fn main() {
    let xml = CString::new(include_str!("../../lander.xml")).unwrap();
    // SAFETY: `xml` is a valid C string for the whole call.
    let scene = unsafe { scene_new(xml.as_ptr(), -GRAVITY_M_S2) };
    assert!(!scene.is_null(), "Basilisk refused the scene");
    let fall_s = (2.0 * (START_M - TOUCH_M) / GRAVITY_M_S2).sqrt();
    let (mut fall_error, mut contact_s, mut peak_n) = (0f64, None, 0f64);
    let mut out = [0.0; 14];
    let started = Instant::now();
    for k in 1..=STEPS {
        // SAFETY: `scene` is live and `out` holds the fourteen doubles written.
        let status = unsafe { scene_step(scene, k * STEP_NS, out.as_mut_ptr()) };
        assert_eq!(status, 0, "Basilisk step failed");
        let t = (k * STEP_NS) as f64 * 1e-9;
        if t < fall_s - 1e-3 {
            fall_error = fall_error.max((out[2] - (START_M - 0.5 * GRAVITY_M_S2 * t * t)).abs());
        }
        if out[13] > 0.0 {
            contact_s.get_or_insert(t);
            peak_n = peak_n.max(out[13]);
        }
    }
    let spent = started.elapsed();
    // SAFETY: created by scene_new and freed once.
    unsafe { scene_free(scene) };
    let weight = MASS_KG * GRAVITY_M_S2;
    println!("free fall error {fall_error:.1e} m");
    println!(
        "first contact {:.3} s, expected {fall_s:.3} s",
        contact_s.expect("never landed")
    );
    println!("peak normal force {:.1} times weight", peak_n / weight);
    println!(
        "after 10 s: height {:.5} m, speed {:.1e} m/s",
        out[2],
        out[9].abs()
    );
    println!("resting force {:.4} N, weight {weight:.4} N", out[13]);
    println!(
        "{:.1} us per 1 ms step",
        spent.as_secs_f64() * 1e6 / STEPS as f64
    );
}
