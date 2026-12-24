//! One turning spacecraft against answers worked out by hand.

use talaria_basilisk::{Craft, CraftState, Gravity, Push};

const S: u64 = 1_000_000_000;
const STILL: CraftState = CraftState {
    time_ns: 7,
    position_m: [0.0; 3],
    velocity_m_s: [0.0; 3],
    mass_kg: 1200.0,
    sigma: [0.0; 3],
    omega_rad_s: [0.0; 3],
};
const INERTIA: [[f64; 3]; 3] = [[300.0, 0.0, 0.0], [0.0, 500.0, 0.0], [0.0, 0.0, 700.0]];

fn fly(craft: &mut Craft, push: &Push, seconds: u64) -> CraftState {
    (1..=100 * seconds)
        .map(|k| craft.step(push, 7 + k * S / 100).unwrap())
        .last()
        .unwrap()
}

fn close(got: [f64; 3], expected: [f64; 3], tolerance: f64) {
    let error = got.iter().zip(expected).map(|(g, e)| (g - e).abs());
    assert!(
        error.fold(0.0, f64::max) <= tolerance,
        "{got:?} is not {expected:?} within {tolerance}"
    );
}

#[test]
fn a_steady_torque_turns_it_about_one_axis() {
    let mut c = Craft::new(1000.0, INERTIA, Gravity::Uniform([0.0, 0.0, -3.0]), STILL).unwrap();
    let push = Push {
        torque_body_n_m: [0.0, 100.0, 0.0],
        ..Push::default()
    };
    let end = fly(&mut c, &push, 2);
    close(end.omega_rad_s, [0.0, 0.4, 0.0], 1e-12);
    // The turn is 0.4 rad, and the parameters are the axis times tan(angle / 4).
    close(end.sigma, [0.0, 0.1_f64.tan(), 0.0], 1e-10);
    close(end.position_m, [0.0, 0.0, -6.0], 1e-9);
}

#[test]
fn a_body_force_turns_with_the_body() {
    // A quarter turn about y takes the body's z axis to the world's x axis.
    let turned = CraftState {
        sigma: [0.0, (std::f64::consts::PI / 8.0).tan(), 0.0],
        ..STILL
    };
    let mut c = Craft::new(1000.0, INERTIA, Gravity::Uniform([0.0, 0.0, -3.0]), turned).unwrap();
    let push = Push {
        force_body_n: [0.0, 0.0, 2400.0],
        force_world_n: [0.0, 1200.0, 0.0],
        ..Push::default()
    };
    close(fly(&mut c, &push, 1).velocity_m_s, [2.0, 1.0, -3.0], 1e-9);
}

#[test]
fn a_free_spin_keeps_its_angular_momentum_and_energy_as_propellant_drains() {
    let spinning = CraftState {
        omega_rad_s: [0.3, -0.2, 0.5],
        ..STILL
    };
    let mut c = Craft::new(
        1000.0,
        INERTIA,
        Gravity::Uniform([0.0, 0.0, -3.0]),
        spinning,
    )
    .unwrap();
    let push = Push {
        flow_kg_s: 5.0,
        ..Push::default()
    };
    let end = fly(&mut c, &push, 10);
    let sums = |w: [f64; 3]| {
        let j = [300.0, 500.0, 700.0];
        let h = (0..3).map(|i| (j[i] * w[i]).powi(2)).sum::<f64>().sqrt();
        [h, (0..3).map(|i| j[i] * w[i] * w[i]).sum::<f64>(), 0.0]
    };
    close(sums(end.omega_rad_s), sums(spinning.omega_rad_s), 1e-7);
    assert!((end.mass_kg - 1150.0).abs() < 1e-9);
}

#[test]
fn a_circular_orbit_closes() {
    let (mu, radius) = (3.986004418e14_f64, 6.778e6_f64);
    let speed = (mu / radius).sqrt();
    let start = CraftState {
        position_m: [radius, 0.0, 0.0],
        velocity_m_s: [0.0, speed, 0.0],
        ..STILL
    };
    let mut c = Craft::new(1000.0, INERTIA, Gravity::Planet(mu), start).unwrap();
    let period = std::f64::consts::TAU * radius / speed;
    let end = (1..=5000)
        .map(|k| {
            let at = 7 + (period * 1e9 * f64::from(k) / 5000.0) as u64;
            c.step(&Push::default(), at).unwrap()
        })
        .last()
        .unwrap();
    close(end.position_m, start.position_m, 1e-3);
    close(end.velocity_m_s, start.velocity_m_s, 1e-6);
}

#[test]
fn nonsense_is_refused() {
    let down = Gravity::Uniform([0.0, 0.0, -3.0]);
    assert!(Craft::new(1300.0, INERTIA, down, STILL).is_err()); // heavier dry than wet
    assert!(Craft::new(1000.0, [[0.0; 3]; 3], down, STILL).is_err());
    assert!(Craft::new(1000.0, INERTIA, Gravity::Uniform([0.0; 3]), STILL).is_err());
    assert!(Craft::new(1000.0, INERTIA, Gravity::Planet(-1.0), STILL).is_err());
    let lost = CraftState {
        position_m: [f64::NAN, 0.0, 0.0],
        ..STILL
    };
    assert!(Craft::new(1000.0, INERTIA, down, lost).is_err());
}
