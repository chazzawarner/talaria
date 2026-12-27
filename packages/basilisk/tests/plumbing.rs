//! Liquid in tanks and pipes, against sums made by hand.

use talaria_basilisk::{Error, Orbit, Scene};

const S: u64 = 1_000_000_000;
const STEP: u64 = S / 100;
/// A hull 4 m off the scene's origin, with two tanks along z whose middles are 8 m apart. Hinges, slides and a
/// free joint are all at rest at first. The liquid is 100 kg to the metre.
const HULL: &str = r#"<mujoco><option tolerance="1e-14" iterations="200"/><default><geom contype="0" conaffinity="0"/></default><worldbody>
  <body name="hull" pos="4 0 0"><freejoint/><inertial pos="0 0 0" mass="1000" diaginertia="4000 5000 3000"/>
    <site name="middle"/><site name="a" pos="-3 0 -2"/><site name="b" pos="3 1 -2"/>
    <body name="left" pos="-4 0 0"><joint name="left" type="slide" axis="0 0 1" limited="true" range="-1 1" solreflimit="0.05 1"/>
      <inertial pos="0 0 0" mass="300" diaginertia="60 60 90"/></body>
    <body name="right" pos="4 0 0"><joint name="right" type="slide" axis="0 0 1" limited="true" range="-1 1" solreflimit="0.05 1"/>
      <inertial pos="0 0 0" mass="100" diaginertia="20 20 30"/></body>
  </body>
</worldbody></mujoco>"#;

fn hull() -> Scene {
    let mut s = Scene::new(HULL, [0.0; 3], STEP, &["middle"]).unwrap();
    for body in ["left", "right"] {
        s.hold_in_tank(body, body, 100.0, -5.0, 5.0).unwrap();
    }
    s
}

fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

fn turned(q: [f64; 4], v: [f64; 3]) -> [f64; 3] {
    let u = [q[1], q[2], q[3]];
    let t = cross(u, v).map(|x| 2.0 * x);
    let w = cross(u, t);
    [0, 1, 2].map(|i| v[i] + q[0] * t[i] + w[i])
}

fn near(a: [f64; 3], b: [f64; 3], within: f64) {
    assert!(
        (0..3).all(|i| (a[i] - b[i]).abs() < within),
        "{a:?} is not {b:?}"
    );
}

#[test]
fn liquid_falls_to_the_end_of_its_tank_and_rests_at_its_depth() {
    // The same liquid in both, so that the hull is not turned.
    let even = HULL.replace(
        r#"mass="300" diaginertia="60 60 90""#,
        r#"mass="100" diaginertia="20 20 30""#,
    );
    let mut s = Scene::new(&even, [0.0; 3], STEP, &["middle"]).unwrap();
    for body in ["left", "right"] {
        s.hold_in_tank(body, body, 100.0, -5.0, 5.0).unwrap();
    }
    // 1200 kg pushed at 140 N: but the liquid floats, so at first the hull alone gathers speed.
    s.push("middle", [0.0, 0.0, 140.0], [0.0; 3]).unwrap();
    s.advance(2 * S).unwrap();
    let fallen = 0.5 * 0.14 * 4.0;
    assert!((s.joint("left").unwrap() + fallen).abs() < 1e-9);
    s.advance(60 * S).unwrap();
    assert!((s.joint("left").unwrap() - (-5.0 + 0.5)).abs() < 1e-3);
    assert!((s.joint("right").unwrap() - (-5.0 + 0.5)).abs() < 1e-3);
    // Nothing was lost in the landing.
    near(
        s.totals().unwrap().momentum_n_s,
        [0.0, 0.0, 140.0 * 60.0],
        1e-6,
    );
}

#[test]
fn a_flow_moves_the_hull_the_other_way_and_the_whole_nowhere() {
    let mut s = hull();
    let pipe = s.pipe("left", "right", &["middle"]).unwrap();
    let start = s.totals().unwrap().centre_of_mass_m;
    s.pump(pipe, 5.0, 2 * S).unwrap();
    s.advance(20 * S).unwrap();
    // 5 kg/s over 8 m, one way in the pipe and the other in everything else.
    let t = s.totals().unwrap();
    near(t.momentum_n_s, [-40.0, 0.0, 0.0], 1e-6);
    s.pump(pipe, 0.0, 2 * S).unwrap();
    s.advance(30 * S).unwrap();
    let t = s.totals().unwrap();
    assert!((s.mass("left").unwrap() - 200.0).abs() < 1e-9);
    assert!((s.mass("right").unwrap() - 200.0).abs() < 1e-9);
    near(t.momentum_n_s, [0.0; 3], 1e-9);
    near(t.centre_of_mass_m, start, 1e-6);
    // 100 kg went 8 m, so the 1400 kg of the whole went back by 8/14 of a metre to keep its middle.
    let moved = s.body("hull").unwrap().position_m[0] - 4.0;
    assert!((moved + 100.0 * 8.0 / 1400.0).abs() < 1e-3, "{moved}");
}

/// Turning, so that the flow is swung sideways too, and with the tanks' contents against their ends.
/// The two are of different shapes, or what a kilogram has for its own turning would cancel.
fn spun(piped: bool) -> (f64, f64) {
    let uneven = HULL.replace(
        r#"mass="100" diaginertia="20 20 30""#,
        r#"mass="100" diaginertia="300 200 400""#,
    );
    let mut s = Scene::new(&uneven, [0.0; 3], STEP, &["middle"]).unwrap();
    for body in ["left", "right"] {
        s.hold_in_tank(body, body, 100.0, -5.0, 5.0).unwrap();
    }
    let pipe = s.pipe("left", "right", &["a", "b"]).unwrap();
    s.set_velocity("hull", [0.1, 0.0, 0.0], [0.05, 0.02, 0.1])
        .unwrap();
    s.advance(100 * S).unwrap();
    let before = s.totals().unwrap();
    s.pump(pipe, 5.0, 2 * S).unwrap();
    s.advance(120 * S).unwrap();
    let t = s.totals().unwrap();
    // What the liquid in the pipe has, from where the bodies are.
    let hull = s.body("hull").unwrap();
    let on = |p: [f64; 3]| {
        let v = turned(hull.quaternion, p);
        [0, 1, 2].map(|i| hull.position_m[i] + v[i])
    };
    let way = [
        s.body("left").unwrap().position_m,
        on([-3.0, 0.0, -2.0]),
        on([3.0, 1.0, -2.0]),
        s.body("right").unwrap().position_m,
    ];
    let flow = if piped { 5.0 } else { 0.0 };
    let (mut p, mut l) = (t.momentum_n_s, t.angular_momentum_n_m_s);
    for pair in way.windows(2) {
        let swept = cross(pair[0], pair[1]);
        for i in 0..3 {
            p[i] += flow * (pair[1][i] - pair[0][i]);
            l[i] += flow * swept[i];
        }
    }
    let off = |a: [f64; 3], b: [f64; 3]| (0..3).map(|i| (a[i] - b[i]).powi(2)).sum::<f64>().sqrt();
    (
        off(p, before.momentum_n_s),
        off(l, before.angular_momentum_n_m_s),
    )
}

#[test]
fn a_turning_craft_keeps_its_momentum_with_what_the_pipe_carries() {
    let (p, l) = spun(true);
    assert!(p < 1e-4 && l < 1e-3, "{p} N s, {l} N m s");
    // And the sum above would show it if the pipe's share were left out.
    let (p, l) = spun(false);
    assert!(p > 30.0 && l > 30.0, "{p} N s, {l} N m s");
}

#[test]
fn burning_from_a_tank_that_is_also_filled_adds_up() {
    let mut s = hull();
    let pipe = s.pipe("left", "right", &["a"]).unwrap();
    s.burn("right", 2.0).unwrap();
    s.pump(pipe, 3.0, S).unwrap();
    s.advance(11 * S).unwrap();
    assert!((s.mass("left").unwrap() - (300.0 - 1.5 - 30.0)).abs() < 1e-9);
    assert!((s.mass("right").unwrap() - (100.0 + 31.5 - 22.0)).abs() < 1e-9);
    assert!((s.mass("hull").unwrap() - 1000.0).abs() < 1e-12);
}

#[test]
fn it_works_in_orbit_too() {
    let (mu, r) = (3.986004418e14_f64, 6.7e6_f64);
    let orbit = Orbit {
        mu_m3_s2: mu,
        position_m: [r, 0.0, 0.0],
        velocity_m_s: [0.0, (mu / r).sqrt(), 0.0],
    };
    let mut s = Scene::in_orbit(HULL, orbit, STEP, &["middle"], &[]).unwrap();
    let pipe = s.pipe("left", "right", &["middle"]).unwrap();
    s.pump(pipe, 5.0, S).unwrap();
    s.advance(10 * S).unwrap();
    assert!((s.mass("left").unwrap() - 252.5).abs() < 1e-9);
}

#[test]
fn nonsense_is_refused() {
    let mut s = hull();
    assert!(s.hold_in_tank("left", "left", 100.0, -5.0, 5.0).is_err()); // twice
    let mut s = Scene::new(HULL, [0.0; 3], STEP, &[]).unwrap();
    assert!(s.hold_in_tank("left", "left", 100.0, 0.0, 2.0).is_err()); // too small
    assert!(s.hold_in_tank("left", "right", 100.0, -5.0, 5.0).is_err()); // not its joint
    assert!(matches!(
        s.hold_in_tank("none", "left", 1.0, 0.0, 1.0),
        Err(Error::NoSuchName(_))
    ));
    assert!(s.pipe("left", "left", &["a"]).is_err() && s.pipe("left", "right", &[]).is_err());
    assert!(s.pipe("left", "right", &["nowhere"]).is_err() && s.pump(0, 1.0, 0).is_err());
    let pipe = s.pipe("left", "right", &["a"]).unwrap();
    assert!(s.pump(pipe, -1.0, 0).is_err());
    s.advance(STEP).unwrap();
    assert!(s.pump(pipe, 1.0, u64::MAX).is_err()); // ends after the clock does
    assert!(s.pipe("left", "right", &["a"]).is_err());
}

#[test]
fn moving_liquid_outward_on_a_spinning_craft_takes_eulers_torque() {
    // Euler's equation for a pump: torque = flow x spin x (r2^2 - r1^2). Here 5 kg/s goes from 1 m to 5 m
    // off the axis of a craft so heavy that its spin hardly changes.
    let model = r#"<mujoco><option tolerance="1e-14" iterations="200"/><worldbody>
      <body name="hull"><freejoint/><inertial pos="0 0 0" mass="1e6" diaginertia="1e7 1e7 1e7"/><site name="on"/>
        <body name="in" pos="1 0 0"><joint name="in" type="slide" axis="0 0 1" limited="true" range="-1 1"/>
          <inertial pos="0 0 0" mass="300" diaginertia="60 60 90"/></body>
        <body name="out" pos="5 0 0"><joint name="out" type="slide" axis="0 0 1" limited="true" range="-1 1"/>
          <inertial pos="0 0 0" mass="300" diaginertia="60 60 90"/></body>
      </body></worldbody></mujoco>"#;
    let mut s = Scene::new(model, [0.0; 3], STEP, &["on"]).unwrap();
    let pipe = s.pipe("in", "out", &["on"]).unwrap();
    s.set_velocity("hull", [0.0; 3], [0.0, 0.0, 0.1]).unwrap();
    s.pump(pipe, 5.0, S).unwrap();
    s.advance(20 * S).unwrap();
    let slowed = 0.1 - s.body("hull").unwrap().omega_rad_s[2];
    let torque = 5.0 * 0.1 * (25.0 - 1.0);
    let wanted = torque * 19.5 / 1e7; // the flow took a second to build up
    assert!((slowed / wanted - 1.0).abs() < 2e-3, "{slowed} {wanted}");
}

#[test]
fn flow_does_not_overshoot_when_a_step_would_cross_the_end_of_its_ramp() {
    let mut s = hull();
    let pipe = s.pipe("left", "right", &["a", "b"]).unwrap();
    // Steps then start at 15 ms, and would end at 25: past the end, at 22.
    s.pump(pipe, 5.0, 22_000_000).unwrap();
    s.advance(15_000_000).unwrap();
    s.advance(55_000_000).unwrap();
    let crossed = 5.0 * (0.022 / 2.0 + 0.033);
    assert!((s.mass("right").unwrap() - 100.0 - crossed).abs() < 1e-9);
}
