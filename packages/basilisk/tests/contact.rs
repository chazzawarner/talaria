//! The contact scene against answers worked out by hand.

use talaria_basilisk::{Error, Scene};

const MS: u64 = 1_000_000;
const S: u64 = 1000 * MS;

/// Two 2 kg balls 1 m either side of the origin, with a weld that starts open.
const BALLS: &str = r#"<mujoco><worldbody>
  <body name="a" pos="-1 0 0"><freejoint/><site name="a_site" euler="0 90 0"/>
    <geom type="sphere" size="0.25" mass="2"/></body>
  <body name="b" pos="1 0 0"><freejoint/><geom type="sphere" size="0.25" mass="2"/></body>
</worldbody>
<equality><weld name="latch" body1="a" body2="b" active="false"/></equality></mujoco>"#;

/// A 100 kg block on a spring of 10 kN/m, able to slide up and down.
const SPRING: &str = r#"<mujoco><worldbody><body name="block" pos="0 0 2">
  <joint name="slide" type="slide" axis="0 0 1" stiffness="10000" damping="DAMPING"/>
  <geom type="box" size="0.5 0.5 0.5" mass="100"/></body></worldbody></mujoco>"#;

const BLOCK: &str = r#"<mujoco><worldbody><geom type="plane" size="0 0 1"/>
  <body name="block" pos="0 0 0.6"><freejoint/><geom type="box" size="0.5 0.5 0.5" mass="100"/>
  </body></worldbody></mujoco>"#;

fn close(got: &[f64], expected: &[f64], tolerance: f64) {
    assert_eq!(got.len(), expected.len());
    for (g, e) in got.iter().zip(expected) {
        assert!(
            (g - e).abs() <= tolerance,
            "{got:?} is not {expected:?} within {tolerance}"
        );
    }
}

#[test]
fn gravity_and_thrown_motion() {
    let mut s = Scene::new(BALLS, [0.0, 0.0, -3.711], 10 * MS, &[]).unwrap();
    close(&s.body("a").unwrap().velocity_m_s, &[0.0; 3], 0.0);
    s.set_velocity("a", [1.0, 2.0, 3.0], [0.0; 3]).unwrap();
    close(&s.body("a").unwrap().velocity_m_s, &[1.0, 2.0, 3.0], 1e-15);
    s.advance(2 * S).unwrap();
    let a = s.body("a").unwrap();
    close(&a.position_m, &[1.0, 4.0, 6.0 - 0.5 * 3.711 * 4.0], 1e-12);
    close(&a.velocity_m_s, &[1.0, 2.0, 3.0 - 2.0 * 3.711], 1e-12);
    let t = s.totals().unwrap();
    let speed = |v: [f64; 3]| v.iter().map(|x| x * x).sum::<f64>();
    let b = s.body("b").unwrap();
    close(
        &[t.kinetic_j],
        &[speed(a.velocity_m_s) + speed(b.velocity_m_s)],
        1e-10,
    );
    close(
        &[t.potential_j],
        &[2.0 * 3.711 * (a.position_m[2] + b.position_m[2])],
        1e-10,
    );
}

#[test]
fn force_and_torque_follow_the_sites_axes() {
    // The site's z axis is the body's x axis.
    let mut s = Scene::new(BALLS, [0.0; 3], 10 * MS, &["a_site"]).unwrap();
    s.set_velocity("b", [0.0, 50.0, 0.0], [0.0; 3]).unwrap(); // out of the way
    s.push("a_site", [0.0, 0.0, 4.0], [0.0, 0.0, 0.1]).unwrap();
    s.advance(S).unwrap();
    let a = s.body("a").unwrap();
    close(&a.velocity_m_s, &[2.0, 0.0, 0.0], 1e-12);
    let inertia = 0.4 * 2.0 * 0.25 * 0.25;
    close(&a.omega_rad_s, &[0.1 / inertia, 0.0, 0.0], 1e-9);
    s.push("a_site", [0.0; 3], [0.0; 3]).unwrap();
    s.advance(2 * S).unwrap();
    close(&s.body("a").unwrap().velocity_m_s, &[2.0, 0.0, 0.0], 1e-12);
}

#[test]
fn turn_rate_is_in_body_axes_and_angular_momentum_about_the_origin() {
    // Off centre, so that the motion of the centre of mass counts too.
    let model = BALLS.replace(r#"pos="1 0 0""#, r#"pos="3 0 0""#);
    let mut s = Scene::new(&model, [0.0; 3], 10 * MS, &[]).unwrap();
    s.set_velocity("a", [0.0, 0.5, 0.0], [0.0, 0.0, 1.0])
        .unwrap();
    s.set_velocity("b", [0.0, 0.0, 0.3], [2.0, 0.0, 0.0])
        .unwrap();
    s.advance(S).unwrap();
    close(&s.body("a").unwrap().omega_rad_s, &[0.0, 0.0, 1.0], 1e-12);
    let inertia = 0.4 * 2.0 * 0.25 * 0.25;
    let t = s.totals().unwrap();
    close(
        &t.angular_momentum_n_m_s,
        &[2.0 * inertia, -3.0 * 2.0 * 0.3, inertia - 1.0 * 2.0 * 0.5],
        1e-12,
    );
    close(&t.momentum_n_s, &[0.0, 1.0, 0.6], 1e-12);
}

#[test]
fn a_turned_body_reports_its_turn_rate_in_its_own_axes() {
    // A quarter turn about y takes the body's x axis to the world's -z.
    let turned = BALLS.replace(r#"pos="1 0 0""#, r#"pos="1 0 0" euler="0 90 0""#);
    let mut s = Scene::new(&turned, [0.0; 3], 10 * MS, &[]).unwrap();
    s.set_velocity("b", [0.0; 3], [2.0, 0.0, 0.0]).unwrap();
    s.advance(S).unwrap();
    close(&s.body("b").unwrap().omega_rad_s, &[2.0, 0.0, 0.0], 1e-12);
    let spin = 2.0 * 0.4 * 2.0 * 0.25 * 0.25;
    close(
        &s.totals().unwrap().angular_momentum_n_m_s,
        &[0.0, 0.0, -spin],
        1e-12,
    );
}

#[test]
fn a_bodys_velocity_is_that_of_its_origin_not_its_centre_of_mass() {
    let model = r#"<mujoco><worldbody><body name="a"><freejoint/>
      <geom type="sphere" size="0.1" mass="1" pos="0.5 0 0"/></body></worldbody></mujoco>"#;
    let mut s = Scene::new(model, [0.0; 3], MS, &[]).unwrap();
    s.set_velocity("a", [0.0, 0.0, 1.0], [0.0, 0.0, 2.0])
        .unwrap();
    close(&s.body("a").unwrap().velocity_m_s, &[0.0, 0.0, 1.0], 1e-12);
    close(&s.totals().unwrap().momentum_n_s, &[0.0, 1.0, 1.0], 1e-12);
}

#[test]
fn what_is_read_belongs_to_the_end_of_the_step() {
    let model = SPRING.replace("DAMPING", "0");
    let mut s = Scene::new(&model, [0.0, 0.0, -9.0], 20 * MS, &[]).unwrap();
    s.advance(20 * MS).unwrap();
    let expected = 0.09 * (0.2_f64.cos() - 1.0);
    close(&[s.joint("slide").unwrap()], &[expected], 1e-7);
}

#[test]
fn a_spring_settles_under_the_weight() {
    let model = SPRING.replace("DAMPING", "2000");
    let mut s = Scene::new(&model, [0.0, 0.0, -9.0], MS, &[]).unwrap();
    s.advance(10 * S).unwrap();
    close(&[s.joint("slide").unwrap()], &[-0.09], 1e-12);
    let t = s.totals().unwrap();
    close(
        &[t.potential_j],
        &[100.0 * 9.0 * (2.0 - 0.09) + 0.5 * 10_000.0 * 0.09 * 0.09],
        1e-8,
    );
}

#[test]
fn an_undamped_spring_keeps_its_energy_and_its_period() {
    let model = SPRING.replace("DAMPING", "0");
    let mut s = Scene::new(&model, [0.0, 0.0, -9.0], MS, &[]).unwrap();
    let energy = |s: &Scene| {
        let t = s.totals().unwrap();
        t.kinetic_j + t.potential_j
    };
    let start = energy(&s);
    let period = std::f64::consts::TAU / 10.0;
    s.advance((period / 2.0 * 1e9) as u64).unwrap();
    close(&[s.joint("slide").unwrap()], &[-0.18], 1e-9);
    s.advance(10 * S).unwrap();
    close(&[energy(&s)], &[start], 1e-6);
}

#[test]
fn a_block_at_rest_presses_with_its_weight() {
    let mut s = Scene::new(BLOCK, [0.0, 0.0, -3.711], MS, &[]).unwrap();
    s.advance(5 * S).unwrap();
    let t = s.totals().unwrap();
    assert_eq!(t.contacts, 4);
    close(&[t.normal_force_n], &[371.1], 1e-3);
    close(&t.contact_force_n, &[0.0, 0.0, 371.1], 1e-3);
}

/// Mid-impact, the force changes within a step. It must be the one for the state read with it, not
/// one left over from the integrator's last trial. A new scene in that state has no last trial.
#[test]
fn contact_force_belongs_to_the_end_of_the_step() {
    let gravity = [0.0, 0.0, -3.711];
    let mut s = Scene::new(BLOCK, gravity, 5 * MS, &[]).unwrap();
    let mut compared = 0;
    for step in 1..=80 {
        s.advance(step * 5 * MS).unwrap();
        let (block, force) = (s.body("block").unwrap(), s.totals().unwrap().normal_force_n);
        if force == 0.0 {
            continue;
        }
        let [x, y, z] = block.position_m;
        let [w, i, j, k] = block.quaternion;
        let here = format!(r#"pos="{x:e} {y:e} {z:e}" quat="{w:e} {i:e} {j:e} {k:e}""#);
        let model = BLOCK.replace(r#"pos="0 0 0.6""#, &here);
        let mut fresh = Scene::new(&model, gravity, 5 * MS, &[]).unwrap();
        fresh
            .set_velocity("block", block.velocity_m_s, block.omega_rad_s)
            .unwrap();
        let expected = fresh.totals().unwrap().normal_force_n;
        close(&[force], &[expected], 1e-3 * expected);
        compared += 1;
    }
    assert!(compared > 10, "{compared}");
}

#[test]
fn a_closed_latch_holds_and_an_open_one_does_not() {
    for closed in [true, false] {
        let mut s = Scene::new(BALLS, [0.0; 3], MS, &[]).unwrap();
        s.set_velocity("a", [-0.1, 0.0, 0.0], [0.0; 3]).unwrap();
        s.latch("latch", closed).unwrap();
        s.advance(10 * S).unwrap();
        let gap = s.body("b").unwrap().position_m[0] - s.body("a").unwrap().position_m[0];
        close(&[gap], &[if closed { 2.0 } else { 3.0 }], 1e-3);
        close(&s.totals().unwrap().momentum_n_s, &[-0.2, 0.0, 0.0], 1e-12);
    }
}

#[test]
fn a_latch_reports_the_force_it_passes_on() {
    let mut s = Scene::new(BALLS, [0.0; 3], MS, &["a_site"]).unwrap();
    // The site's z is the world's x. The twist passes through the latch too, and is not a force.
    s.push("a_site", [0.0, 0.0, 4.0], [0.0, 0.0, 0.04]).unwrap();
    s.advance(S).unwrap();
    close(&s.totals().unwrap().latch_force_n, &[0.0; 3], 0.0);
    s.latch("latch", true).unwrap();
    s.advance(20 * S).unwrap();
    // 4 N on two equal balls: the latch holds a back with half, and pulls b along with it.
    close(&s.totals().unwrap().latch_force_n, &[-2.0, 0.0, 0.0], 1e-3);
}

#[test]
fn a_latch_grips_the_bodies_where_it_finds_them() {
    let mut s = Scene::new(BALLS, [0.0; 3], MS, &[]).unwrap();
    s.set_velocity("a", [0.0, 0.2, 0.0], [0.0, 0.0, 0.1])
        .unwrap();
    s.set_velocity("b", [0.0, 0.0, 0.1], [0.1, 0.0, 0.0])
        .unwrap();
    s.advance(S).unwrap();
    let before = s.totals().unwrap();
    // How b is turned as a sees it: the product of a's quaternion, reversed, and b's.
    let turned = |s: &Scene| {
        let [w, x, y, z] = s.body("a").unwrap().quaternion;
        let [r, i, j, k] = s.body("b").unwrap().quaternion;
        [
            w * r + x * i + y * j + z * k,
            w * i - x * r - y * k + z * j,
            w * j + x * k - y * r - z * i,
            w * k - x * j + y * i - z * r,
        ]
    };
    let angle = turned(&s);
    s.latch("latch", true).unwrap();
    s.advance(60 * S).unwrap();
    let (a, b) = (s.body("a").unwrap(), s.body("b").unwrap());
    let d: Vec<_> = (0..3).map(|i| b.position_m[i] - a.position_m[i]).collect();
    let gap = d.iter().map(|x| x * x).sum::<f64>().sqrt();
    // They were 2 m apart in x, 0.2 m in y and 0.1 m in z when it closed.
    close(&[gap], &[(4.0_f64 + 0.04 + 0.01).sqrt()], 1e-3);
    close(&turned(&s), &angle, 1e-3);
    // They now turn as one, and about the same axis in the world.
    let after = s.totals().unwrap();
    close(&after.momentum_n_s, &before.momentum_n_s, 1e-10);
    close(
        &after.angular_momentum_n_m_s,
        &before.angular_momentum_n_m_s,
        1e-4,
    );
    let rate = |w: [f64; 3]| w.iter().map(|x| x * x).sum::<f64>().sqrt();
    close(&[rate(a.omega_rad_s)], &[rate(b.omega_rad_s)], 1e-5);
}

#[test]
fn wrong_names_and_models_are_refused() {
    assert!(Scene::new("<mujoco><nonsense/></mujoco>", [0.0; 3], MS, &[]).is_err());
    assert!(Scene::new(BALLS, [0.0; 3], 0, &[]).is_err());
    assert!(Scene::new(BALLS, [0.0; 3], MS, &["nowhere"]).is_err());
    let mut s = Scene::new(BALLS, [0.0; 3], MS, &[]).unwrap();
    assert_eq!(s.body("c").unwrap_err(), Error::NoSuchName("c".into()));
    assert!(s.joint("c").is_err() && s.latch("c", true).is_err());
    assert!(s.push("a_site", [0.0; 3], [0.0; 3]).is_err());
    assert!(s.set_velocity("c", [0.0; 3], [0.0; 3]).is_err());
    assert_eq!(s.advance(0), Err(Error::NotInFuture));
    s.advance(MS).unwrap();
    assert!(s.set_velocity("a", [0.0; 3], [0.0; 3]).is_err()); // too late
}

#[test]
fn a_latch_keeps_its_grip_while_a_body_burns() {
    let mut s = Scene::new(BALLS, [0.0; 3], MS, &[]).unwrap();
    s.set_velocity("a", [-0.1, 0.0, 0.0], [0.0; 3]).unwrap();
    s.advance(5 * S).unwrap(); // away from where the model was drawn
    let apart = |s: &Scene| s.body("b").unwrap().position_m[0] - s.body("a").unwrap().position_m[0];
    s.latch("latch", true).unwrap();
    let held = apart(&s);
    s.burn("b", 0.05).unwrap();
    s.advance(10 * S).unwrap();
    assert!((apart(&s) - held).abs() < 1e-3, "{held} {}", apart(&s));
}

#[test]
fn each_body_feels_only_what_touches_it() {
    // A disc on a slab on a bench, with gravity a little aslant so that friction has work to do. MuJoCo puts a
    // disc before a box, so the lower of the two comes second in one pair and the upper in the other.
    const STACK: &str = r#"<mujoco><default><geom friction="1"/></default><worldbody>
      <body name="disc" pos="0 0 0.35"><freejoint/><geom type="cylinder" size="0.2 0.05" mass="3"/></body>
      <body name="bench"><geom type="box" size="1 1 0.1"/></body>
      <body name="slab" pos="0 0 0.2"><freejoint/><geom type="box" size="0.4 0.3 0.1" mass="10"/></body>
    </worldbody></mujoco>"#;
    let mut s = Scene::new(STACK, [0.5, -0.3, -10.0], 2 * MS, &[]).unwrap();
    s.advance(S).unwrap();
    let pairs = [
        ("slab", "disc", -3.0),
        ("disc", "slab", 3.0),
        ("slab", "bench", 13.0),
        ("bench", "slab", -13.0),
        ("disc", "bench", 0.0),
    ];
    let mut mean = [[0.0; 4]; 5];
    let samples = 200;
    for _ in 0..samples {
        let next = s.time_ns() + 2 * MS;
        s.advance(next).unwrap();
        for (sum, (on, by, _)) in mean.iter_mut().zip(pairs) {
            let (f, pressing) = s.touch(on, by).unwrap();
            for (total, x) in sum.iter_mut().zip([f[0], f[1], f[2], pressing]) {
                *total += x / f64::from(samples);
            }
        }
    }
    for (got, (_, _, carried)) in mean.iter().zip(pairs) {
        // What is carried is held up, and held back along the slope.
        let expected = [-0.5, 0.3, 10.0].map(|g| g * carried);
        close(&got[..2], &expected[..2], 0.02);
        close(&got[2..3], &expected[2..], 0.05);
        close(&got[3..], &[expected[2].abs()], 0.05);
    }
    assert!(matches!(s.touch("slab", "lid"), Err(Error::NoSuchName(_))));
}
