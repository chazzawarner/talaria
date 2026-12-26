//! Air on a body, and propellant leaving it, against answers worked out by hand.

use talaria_basilisk::{Air, Plate, Scene, Slice};

const MS: u64 = 1_000_000;
const S: u64 = 1000 * MS;
const G: f64 = 9.81;

const BODY: &str = r#"<mujoco><worldbody><body name="b" pos="0 0 HEIGHT" euler="TURN"><freejoint/>
  <inertial pos="0 0 0" mass="1000" diaginertia="500 500 100"/><site name="s"/></body></worldbody></mujoco>"#;

fn body(height: f64, turn: &str) -> Scene {
    let model = BODY
        .replace("HEIGHT", &height.to_string())
        .replace("TURN", turn);
    Scene::new(&model, [0.0, 0.0, -G], 10 * MS, &["s"]).unwrap()
}

fn air(density: f64) -> Air {
    Air {
        density_kg_m3: density,
        scale_height_m: 1e12,
        wind_m_s: [0.0; 3],
        nose_drag_area_m2: 0.0,
        tail_drag_area_m2: 0.0,
    }
}

fn plate(hinge: [f64; 3]) -> Plate {
    Plate {
        hinge_m: hinge,
        axis: [0.0, 0.0, 1.0],
        arm_m: [0.0, 1.0, 0.0],
        normal: [1.0, 0.0, 0.0],
        drag_area_m2: 2.0,
    }
}

fn close(got: f64, expected: f64, tolerance: f64) {
    assert!(
        (got - expected).abs() <= tolerance,
        "{got} is not {expected} within {tolerance}"
    );
}

#[test]
fn a_fall_belly_first_nears_its_terminal_speed_as_the_textbook_says() {
    // On its side: v = V tanh(g t / V), with V from drag against weight.
    let mut s = body(0.0, "0 90 0");
    let slices = [
        Slice {
            z_m: -1.0,
            drag_area_m2: 4.0,
            growth_m2: 0.0,
        },
        Slice {
            z_m: 1.0,
            drag_area_m2: 4.0,
            growth_m2: 0.0,
        },
    ];
    s.fly_in("s", air(1.2), &slices, &[]).unwrap();
    s.advance(5 * S).unwrap();
    let limit = (2.0 * 1000.0 * G / (1.2 * 8.0)).sqrt();
    let b = s.body("b").unwrap();
    close(b.velocity_m_s[2], -limit * (G * 5.0 / limit).tanh(), 1e-6);
    close(
        b.position_m[2],
        -limit * limit / G * (G * 5.0 / limit).cosh().ln(),
        1e-6,
    );
}

#[test]
fn density_falls_with_height_and_wind_counts() {
    let mut s = body(3000.0, "0 0 0");
    let mut a = air(1.2);
    a.scale_height_m = 8000.0;
    a.wind_m_s = [3.0, -4.0, 0.0];
    s.fly_in(
        "s",
        a,
        &[Slice {
            z_m: 0.0,
            drag_area_m2: 2.0,
            growth_m2: 0.0,
        }],
        &[],
    )
    .unwrap();
    let (f, q) = s.air_load().unwrap();
    let push = 0.5 * 1.2 * (-3.0f64 / 8.0).exp() * 2.0 * 5.0;
    close(f[0], push * 3.0, 1e-9);
    close(f[1], push * -4.0, 1e-9);
    close(
        f[2].abs() + q.iter().map(|x| x.abs()).sum::<f64>(),
        0.0,
        1e-9,
    );
}

#[test]
fn a_nose_lifts_as_slender_body_theory_has_it() {
    // Normal force = q S sin(2a) cos(a/2) for a body whose section grows from nothing to S.
    let mut s = body(0.0, "0 0 0");
    let nose = Slice {
        z_m: 3.0,
        drag_area_m2: 0.0,
        growth_m2: 1.5,
    };
    s.fly_in("s", air(1.0), &[nose], &[]).unwrap();
    let a = 0.3f64;
    s.set_velocity("b", [10.0 * a.sin(), 0.0, 10.0 * a.cos()], [0.0; 3])
        .unwrap();
    let (f, q) = s.air_load().unwrap();
    let expected = -50.0 * 1.5 * (2.0 * a).sin() * (a / 2.0).cos();
    close(f[0], expected, 1e-9);
    close(q[1], 3.0 * expected, 1e-9);
    // Tail first there is none.
    s.set_velocity("b", [10.0 * a.sin(), 0.0, -10.0 * a.cos()], [0.0; 3])
        .unwrap();
    close(s.air_load().unwrap().0[0], 0.0, 1e-9);
}

#[test]
fn drag_along_the_axis_differs_from_ahead_and_behind() {
    let mut s = body(0.0, "0 0 0");
    let mut a = air(1.0);
    a.nose_drag_area_m2 = 2.0;
    a.tail_drag_area_m2 = 6.0;
    s.fly_in("s", a, &[], &[]).unwrap();
    s.set_velocity("b", [0.0, 0.0, 10.0], [0.0; 3]).unwrap();
    close(s.air_load().unwrap().0[2], -100.0, 1e-9);
    s.set_velocity("b", [0.0, 0.0, -10.0], [0.0; 3]).unwrap();
    close(s.air_load().unwrap().0[2], 300.0, 1e-9);
}

#[test]
fn a_plate_pushes_square_to_itself_and_moves_with_its_hinge() {
    let mut s = body(0.0, "0 0 0");
    s.fly_in("s", air(1.0), &[], &[plate([0.0, 0.0, 5.0])])
        .unwrap();
    s.set_velocity("b", [10.0, 0.0, 0.0], [0.0; 3]).unwrap();
    // Face on: q times drag area, at 5 m up and 1 m out.
    let (f, q) = s.air_load().unwrap();
    close(f[0], -100.0, 1e-9);
    close(q[1], -500.0, 1e-9);
    close(q[2], 100.0, 1e-9);
    // Turned 60 degrees about z: half the flow is square to it, and so is the force.
    let a = 60.0f64.to_radians();
    s.set_plate(0, a).unwrap();
    let (f, q) = s.air_load().unwrap();
    close(f[0], -50.0 * a.cos(), 1e-9);
    close(f[1], -50.0 * a.sin(), 1e-9);
    // Its middle has gone round too: x = -sin(a), y = cos(a), so the arm is square to the force.
    close(q[2], 50.0, 1e-9);
    assert!(s.set_plate(1, 0.0).is_err());
}

#[test]
fn turning_is_damped() {
    let mut s = body(0.0, "0 0 0");
    let ends = [-10.0, 10.0].map(|z_m| Slice {
        z_m,
        drag_area_m2: 2.0,
        growth_m2: 0.0,
    });
    s.fly_in("s", air(1.0), &ends, &[]).unwrap();
    s.set_velocity("b", [0.0; 3], [0.0, 0.5, 0.0]).unwrap();
    // Each end moves at 5 m/s: 0.5 * 2 * 25 N, 10 m out.
    close(s.air_load().unwrap().1[1], -500.0, 1e-9);
}

#[test]
fn a_rocket_loses_mass_and_gains_speed_by_tsiolkovsky() {
    let mut s = Scene::new(
        &BODY.replace("HEIGHT", "0").replace("TURN", "0 0 0"),
        [0.0; 3],
        10 * MS,
        &["s"],
    )
    .unwrap();
    s.push("s", [0.0, 0.0, 60_000.0], [0.0; 3]).unwrap();
    s.burn("b", 20.0).unwrap();
    s.advance(10 * S).unwrap();
    close(s.totals().unwrap().mass_kg, 800.0, 1e-9);
    close(
        s.body("b").unwrap().velocity_m_s[2],
        3000.0 * (1000.0f64 / 800.0).ln(),
        1e-6,
    );
    // Inertia went down with it.
    s.push("s", [0.0; 3], [40.0, 0.0, 0.0]).unwrap();
    s.burn("b", 0.0).unwrap();
    s.advance(11 * S).unwrap();
    close(
        s.body("b").unwrap().omega_rad_s[0],
        40.0 / (500.0 * 0.8),
        1e-9,
    );
}

#[test]
fn nonsense_is_refused() {
    let mut s = body(0.0, "0 0 0");
    assert!(s.air_load().is_err() && s.set_plate(0, 0.0).is_err());
    assert!(s.burn("b", -1.0).is_err() && s.burn("nobody", 1.0).is_err());
    let mut bad = plate([0.0; 3]);
    bad.normal = [2.0, 0.0, 0.0];
    assert!(s.fly_in("s", air(1.0), &[], &[bad]).is_err());
    assert!(s.fly_in("s", air(-1.0), &[], &[]).is_err());
    s.fly_in("s", air(1.0), &[], &[]).unwrap();
    assert!(s.fly_in("s", air(1.0), &[], &[]).is_err());
}
