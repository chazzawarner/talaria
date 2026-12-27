//! A scene that falls round a planet, against Basilisk's spacecraft model and the linear equations.

use talaria_basilisk::{Craft, CraftState, Error, Gravity, Orbit, Push, Scene};

const S: u64 = 1_000_000_000;
const STEP: u64 = S / 50;
const MU: f64 = 3.986004418e14;
const R: f64 = 6.787e6;

/// 100 kg, 300 m above the origin and 200 m ahead; and a second body at the origin, joined to a third.
const CRAFT: &str = r#"<mujoco><worldbody>
  <body name="chaser" pos="300 200 100"><freejoint/><site name="push"/>
    <geom type="box" size="0.5 0.6 0.7" mass="100" contype="0" conaffinity="0"/></body>
  <body name="station"><freejoint/><geom type="sphere" size="1" mass="4e5" contype="0" conaffinity="0"/>
    <body name="ring" pos="0 0 2"><joint name="slide" type="slide" axis="0 0 1" stiffness="100" damping="50"/>
      <geom type="sphere" size="0.1" mass="10" contype="0" conaffinity="0"/></body></body>
</worldbody></mujoco>"#;

fn orbit() -> Orbit {
    Orbit {
        mu_m3_s2: MU,
        position_m: [R, 0.0, 0.0],
        velocity_m_s: [0.0, (MU / R).sqrt(), 0.0],
    }
}

fn apart(a: [f64; 3], b: [f64; 3]) -> f64 {
    (0..3).map(|i| (a[i] - b[i]).powi(2)).sum::<f64>().sqrt()
}

#[test]
fn a_body_flies_as_basilisks_spacecraft_does() {
    let start = orbit();
    let mut scene = Scene::in_orbit(CRAFT, start, STEP, &["push"], &[]).unwrap();
    let mut alone = Craft::new(
        100.0,
        [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
        Gravity::Planet(MU),
        CraftState {
            time_ns: 0,
            position_m: [R + 300.0, 200.0, 100.0],
            velocity_m_s: start.velocity_m_s,
            mass_kg: 100.0,
            sigma: [0.0; 3],
            omega_rad_s: [0.0; 3],
        },
    )
    .unwrap();
    // Pushed for the first minute, then left to fall for twenty.
    let force = [3.0, -2.0, 1.0];
    scene.push("push", force, [0.0; 3]).unwrap();
    let mut end = None;
    for k in 1..=60 * 50 * 20 {
        if k == 60 * 50 + 1 {
            scene.push("push", [0.0; 3], [0.0; 3]).unwrap();
        }
        let push = Push {
            force_world_n: if k <= 60 * 50 { force } else { [0.0; 3] },
            ..Push::default()
        };
        scene.advance(k * STEP).unwrap();
        end = Some(alone.step(&push, k * STEP).unwrap());
    }
    let (o, b, end) = (
        scene.origin().unwrap(),
        scene.body("chaser").unwrap(),
        end.unwrap(),
    );
    let at = [0, 1, 2].map(|i| o.position_m[i] + b.position_m[i]);
    let v = [0, 1, 2].map(|i| o.velocity_m_s[i] + b.velocity_m_s[i]);
    // Against six-million-metre numbers a micrometre is all that rounding leaves.
    assert!(apart(at, end.position_m) < 2e-6);
    assert!(apart(v, end.velocity_m_s) < 1e-8);
    assert!(apart(b.position_m, [300.0, 200.0, 100.0]) > 100.0); // it did go somewhere
}

#[test]
fn what_sits_at_the_origin_stays_there() {
    let mut scene = Scene::in_orbit(CRAFT, orbit(), STEP, &[], &[]).unwrap();
    scene.advance(1000 * S).unwrap();
    // Not quite at it: the ring's 10 kg put the centre of the pair 50 micrometres away.
    assert!(apart(scene.body("station").unwrap().position_m, [0.0; 3]) < 1e-4);
    // Two metres out of the orbit's plane, the tide pulls the ring back by n^2 z against its spring.
    let n = (MU / R.powi(3)).sqrt();
    let given = 10.0 * n * n * 2.0 / 100.0;
    let got = scene.joint("slide").unwrap();
    assert!((got + given).abs() < 0.01 * given, "{got} is not -{given}");
}

#[test]
fn small_offsets_follow_hill_and_clohessy_and_wiltshire() {
    // 1 m further from the planet, at rest among axes that do not turn.
    let model = r#"<mujoco><worldbody><body name="a" pos="1 0 0"><freejoint/>
      <geom type="sphere" size="0.1" mass="1"/></body></worldbody></mujoco>"#;
    let mut scene = Scene::in_orbit(model, orbit(), STEP, &[], &[]).unwrap();
    let n = (MU / R.powi(3)).sqrt();
    let t = 1200.0;
    scene.advance(1200 * S).unwrap();
    // Turning axes see it start with y' = -n x. Then x = 2 - cos(nt), and so on; turn that back.
    let (x0, vy0) = (1.0, -n);
    let (s, c) = (n * t).sin_cos();
    let x = (4.0 - 3.0 * c) * x0 + 2.0 / n * (1.0 - c) * vy0;
    let y = 6.0 * (s - n * t) * x0 + (4.0 * s - 3.0 * n * t) / n * vy0;
    let expected = [c * x - s * y, s * x + c * y, 0.0];
    // The next order of gravity is a metre over the radius of the orbit, about 1e-7.
    assert!(apart(scene.body("a").unwrap().position_m, expected) < 2e-6);
}

#[test]
fn a_motor_pushes_both_ways_and_moves_nothing_overall() {
    let mut scene = Scene::in_orbit(CRAFT, orbit(), STEP, &[], &["slide"]).unwrap();
    scene.drive("slide", 25.0).unwrap();
    scene.advance(60 * S).unwrap();
    // 25 N against a spring of 100 N/m.
    assert!((scene.joint("slide").unwrap() - 0.25).abs() < 1e-3);
    let down = -10.0 * 0.25 / 4e5;
    let moved = scene.body("station").unwrap().position_m[2];
    assert!(
        (moved - down).abs() < 0.05 * down.abs(),
        "{moved} is not {down}"
    );
    assert!(scene.drive("nothing", 1.0).is_err());
}

#[test]
fn steps_may_change_on_the_way() {
    // A ring left ringing on its spring: long steps blur it, by an amount short ones do not.
    let end = |change: Option<u64>| {
        let mut scene = Scene::in_orbit(CRAFT, orbit(), STEP, &["push"], &["slide"]).unwrap();
        scene.drive("slide", 25.0).unwrap();
        if let Some(step) = change {
            scene.set_step(step).unwrap();
        }
        scene.advance(S / 5).unwrap();
        scene.joint("slide").unwrap()
    };
    let fine = end(Some(STEP / 200));
    let (short, long) = ((end(Some(STEP / 2)) - fine).abs(), (end(None) - fine).abs());
    assert!(short < long / 10.0, "{short} against {long}"); // fourth order: 16 times
    let mut scene = Scene::in_orbit(CRAFT, orbit(), STEP, &[], &[]).unwrap();
    assert!(scene.set_step(0).is_err() && scene.set_step(S).is_err());
}

#[test]
fn a_body_without_a_name_falls_too() {
    let model = r#"<mujoco><worldbody><body pos="0 0 100"><freejoint/><geom type="sphere" size="1"/>
      <body name="held"/></body></worldbody></mujoco>"#;
    let mut scene = Scene::in_orbit(model, orbit(), STEP, &[], &[]).unwrap();
    scene.advance(1000 * S).unwrap();
    let z = 100.0 * ((MU / R.powi(3)).sqrt() * 1000.0).cos();
    assert!((scene.body("held").unwrap().position_m[2] - z).abs() < 0.01);
}

#[test]
fn nonsense_is_refused() {
    assert!(matches!(
        Scene::in_orbit(CRAFT, orbit(), S, &[], &[]),
        Err(Error::Invalid(_))
    ));
    let nowhere = Orbit {
        mu_m3_s2: f64::NAN,
        ..orbit()
    };
    assert!(Scene::in_orbit(CRAFT, nowhere, STEP, &[], &[]).is_err());
}

#[test]
fn what_holds_two_craft_together_is_read_with_the_planet_where_it_is_now() {
    // Steps are short: at 20 ms the latch reads up to 4.5% of the turning's share too low.
    // Held 40 m apart, along the line to the planet at first. The tide turns the pair, and pulls on what holds it.
    let model = r#"<mujoco><worldbody>
      <body name="a" pos="0 0 0"><freejoint/><inertial pos="0 0 0" mass="4e5" diaginertia="1e4 1e4 1e4"/></body>
      <body name="b" pos="40 0 0"><freejoint/><inertial pos="0 0 0" mass="1e5" diaginertia="1e4 1e4 1e4"/></body>
    </worldbody><equality><weld name="held" body1="a" body2="b" active="false"/></equality></mujoco>"#;
    let mut scene = Scene::in_orbit(model, orbit(), S / 200, &[], &[]).unwrap();
    scene.latch("held", true).unwrap();
    for minutes in [10, 20, 30] {
        scene.advance(minutes * 60 * S).unwrap();
        let (a, b) = (scene.body("a").unwrap(), scene.body("b").unwrap());
        let up = scene.origin().unwrap().position_m;
        let far = apart(up, [0.0; 3]);
        let along: f64 = (0..3)
            .map(|i| (b.position_m[i] - a.position_m[i]) / 40.0 * up[i] / far)
            .sum();
        // The tide stretches the pair by n^2 (3 cos^2 - 1) of its length, and turning by its rate squared.
        let turning: f64 = a.omega_rad_s.iter().map(|w| w * w).sum();
        let pull = 8e4 * 40.0 * (MU / far.powi(3) * (3.0 * along * along - 1.0) + turning);
        let got = apart(scene.totals().unwrap().latch_force_n, [0.0; 3]);
        assert!((got - pull).abs() < 1e-3 * pull, "{got} is not {pull}");
    }
}

#[test]
fn a_motor_told_to_push_harder_is_read_doing_so_at_once() {
    // A plunger pressed on a plate that is fixed.
    let model = r#"<mujoco><option tolerance="1e-14" iterations="200"/><worldbody>
      <geom name="plate" type="box" size="1 1 0.1"/>
      <body name="press" pos="0 0 0.2"><joint name="slide" type="slide" axis="0 0 1" damping="50"/>
        <geom type="box" size="0.1 0.1 0.1" mass="1"/></body>
    </worldbody></mujoco>"#;
    let mut s = Scene::in_orbit(model, orbit(), STEP, &[], &["slide"]).unwrap();
    s.drive("slide", -20.0).unwrap();
    s.advance(20 * S).unwrap();
    let before = s.touch("press", "world").unwrap().1;
    assert!((before - 20.0).abs() < 0.2, "{before}");
    s.drive("slide", -40.0).unwrap();
    let after = s.touch("press", "world").unwrap().1;
    assert!(after > before + 10.0, "{after}");
}
