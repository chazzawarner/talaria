//! Ropes that are paid out and cut, against sums made by hand.

use talaria_basilisk::{Error, Scene};

const S: u64 = 1_000_000_000;
const STEP: u64 = S / 1000;
const G: f64 = 3.7;
/// A weight of 200 kg under a hook, 5 m down.
const HOOK: &str = r#"<mujoco><default><geom contype="0" conaffinity="0"/></default><worldbody>
  <site name="hook" pos="0 0 9"/>
  <body name="weight" pos="0 0 4"><freejoint/><inertial pos="0 0 0" mass="200" diaginertia="9 9 9"/>
    <site name="eye"/></body>
</worldbody><tendon><spatial name="rope"><site site="hook"/><site site="eye"/></spatial></tendon></mujoco>"#;

fn hook(stiffness: f64, damping: f64, paid: f64) -> Scene {
    let mut s = Scene::new(HOOK, [0.0, 0.0, -G], STEP, &["eye"]).unwrap();
    assert_eq!(s.rope("rope", stiffness, damping, paid).unwrap(), 0);
    s
}

fn height(s: &Scene) -> f64 {
    s.body("weight").unwrap().position_m[2]
}

fn sink(s: &Scene) -> f64 {
    -s.body("weight").unwrap().velocity_m_s[2]
}

fn near(a: f64, b: f64, within: f64) {
    assert!((a - b).abs() < within, "{a} is not {b}");
}

#[test]
fn a_weight_swings_on_its_rope_as_a_damped_spring() {
    let (ea, eta, long) = (1.0e5, 2.0e3, 5.0);
    let mut s = hook(ea, eta, long);
    let (k, c, m): (f64, f64, f64) = (ea / long, eta / long, 200.0);
    let (w, decay, sag) = ((k / m).sqrt(), c / m / 2.0, m * G / k);
    let wd = (w * w - decay * decay).sqrt();
    for ms in [100, 350, 800, 1500] {
        s.advance(ms * STEP).unwrap();
        let t = ms as f64 * 1e-3;
        let (sin, cos) = (wd * t).sin_cos();
        let falls = sag * (1.0 - (-decay * t).exp() * (cos + decay / wd * sin));
        near(4.0 - height(&s), falls, 1e-6);
        let r = s.rope_state(0).unwrap();
        near(r.length_m, 5.0 + falls, 1e-6);
        assert_eq!(r.paid_m, 5.0);
        near(r.pull_n, k * falls + c * sink(&s), 0.02); // a micrometre of stretch
    }
    s.advance(30 * S).unwrap();
    near(s.rope_state(0).unwrap().pull_n, m * G, 1e-3);
    near(4.0 - height(&s), sag, 1e-7);
}

#[test]
fn a_slack_rope_neither_pushes_nor_drags() {
    // 6 m of rope, 5 m apart: it falls the metre freely, however thick the rope's damping.
    let mut s = hook(1.0e5, 5.0e4, 6.0);
    s.set_velocity("weight", [0.0, 0.0, 1.0], [0.0; 3]).unwrap();
    for ms in [200, 500, 900] {
        s.advance(ms * STEP).unwrap();
        let t = ms as f64 * 1e-3;
        near(height(&s), 4.0 + t - G * t * t / 2.0, 1e-9);
        assert_eq!(s.rope_state(0).unwrap().pull_n, 0.0);
    }
    s.advance(20 * S).unwrap();
    near(s.rope_state(0).unwrap().pull_n, 740.0, 1e-3);
}

#[test]
fn a_stretched_rope_that_springs_back_never_pushes() {
    // Damped so heavily that the damper alone would push as the rope shortens.
    let mut s = hook(1.0e5, 4.0e4, 4.9);
    s.set_velocity("weight", [0.0, 0.0, 3.0], [0.0; 3]).unwrap();
    assert_eq!(s.rope_state(0).unwrap().pull_n, 0.0);
    s.advance(20 * STEP).unwrap();
    near(sink(&s), -3.0 + G * 0.02, 1e-9);
}

#[test]
fn rope_paid_out_evenly_carries_the_weight_and_slows_to_a_stop() {
    let mut s = hook(1.0e6, 5.0e4, 5.0);
    s.advance(10 * S).unwrap();
    // 7 m in 6 s, of which 0.4 s gather speed and the last 1 s slows.
    s.pay_out(0, 7.0, 6 * S, 2 * S / 5, S).unwrap();
    let rate = 7.0 / 5.3;
    for (ms, out) in [
        (200, 0.05 * rate),
        (2000, 1.8 * rate),
        (5000, 4.8 * rate),
        (5500, 7.0 - rate * 0.125),
        (6000, 7.0),
        (9000, 7.0),
    ] {
        s.advance(10 * S + ms * STEP).unwrap();
        near(s.rope_state(0).unwrap().paid_m, 5.0 + out, 1e-9);
    }
    s.advance(20 * S).unwrap();
    near(9.0 - height(&s), 12.0 + 740.0 * 12.0 / 1.0e6, 1e-6);

    // Half way, moving steadily, it holds just the weight and falls at the rate of the rope.
    let mut s = hook(1.0e6, 5.0e4, 5.0);
    s.advance(10 * S).unwrap();
    s.pay_out(0, 7.0, 6 * S, 2 * S / 5, S).unwrap();
    s.advance(13 * S).unwrap();
    let r = s.rope_state(0).unwrap();
    near(r.pull_n, 740.0, 1.0);
    near(sink(&s), rate, 0.002);
}

#[test]
fn what_one_end_feels_the_other_does_too_until_it_is_cut() {
    let pair = r#"<mujoco><worldbody>
      <body name="a" pos="0 0 0"><freejoint/><inertial pos="0 0 0" mass="300" diaginertia="50 60 70"/>
        <site name="a" pos="0.3 0 -0.2"/></body>
      <body name="b" pos="1 0 -4"><freejoint/><inertial pos="0 0 0" mass="500" diaginertia="90 80 70"/>
        <site name="b" pos="0 0.4 0.5"/></body>
    </worldbody><tendon><spatial name="rope"><site site="a"/><site site="b"/></spatial></tendon></mujoco>"#;
    let mut s = Scene::new(pair, [0.0; 3], STEP, &["a"]).unwrap();
    s.rope("rope", 2.0e4, 500.0, 3.5).unwrap();
    s.set_velocity("a", [0.0, 0.2, 1.0], [0.0; 3]).unwrap();
    let start = s.totals().unwrap();
    s.advance(400 * STEP).unwrap();
    assert!(s.rope_state(0).unwrap().pull_n > 100.0);
    s.advance(S).unwrap();
    let now = s.totals().unwrap();
    for i in 0..3 {
        near(now.momentum_n_s[i], start.momentum_n_s[i], 1e-9);
        near(
            now.angular_momentum_n_m_s[i],
            start.angular_momentum_n_m_s[i],
            1e-6,
        );
    }
    s.cut(0).unwrap();
    assert_eq!(s.rope_state(0).unwrap().pull_n, 0.0);
    let v = ["a", "b"].map(|b| s.body(b).unwrap().velocity_m_s);
    s.advance(4 * S).unwrap();
    let later = ["a", "b"].map(|b| s.body(b).unwrap().velocity_m_s);
    // Cut, they go straight on, though they are now further apart than the rope was long.
    for (one, other) in v.iter().flatten().zip(later.iter().flatten()) {
        near(*one, *other, 1e-9);
    }
}

#[test]
fn what_cannot_be_is_refused() {
    let mut s = Scene::new(HOOK, [0.0, 0.0, -G], STEP, &["eye"]).unwrap();
    assert!(matches!(
        s.rope("string", 1.0, 0.0, 1.0),
        Err(Error::NoSuchName(_))
    ));
    for (k, c, l) in [
        (0.0, 0.0, 1.0),
        (1.0, -1.0, 1.0),
        (1.0, 0.0, 0.0),
        (f64::NAN, 0.0, 1.0),
    ] {
        assert!(s.rope("rope", k, c, l).is_err());
    }
    assert!(s.cut(0).is_err());
    s.rope("rope", 1.0e4, 0.0, 5.0).unwrap();
    assert!(s.pay_out(1, 1.0, S, 0, 0).is_err());
    assert!(s.pay_out(0, 0.0, S, 0, 0).is_err());
    assert!(s.pay_out(0, 1.0, S, S / 2, S).is_err());
    s.advance(STEP).unwrap();
    assert!(s.rope("rope", 1.0e4, 0.0, 5.0).is_err());
}

#[test]
fn cutting_one_rope_leaves_the_others_as_far_out_as_they_are() {
    let tendon = |name| {
        format!(
            r#"<spatial name="{name}"><site site="hook"/><site site="eye"/></spatial></tendon>"#
        )
    };
    let two = HOOK.replace("</tendon>", &tendon("other"));
    let mut s = Scene::new(&two, [0.0, 0.0, -G], STEP, &["eye"]).unwrap();
    for name in ["rope", "other"] {
        let i = s.rope(name, 1.0e6, 5.0e4, 5.0).unwrap();
        s.pay_out(i, 7.0, 6 * S, 2 * S / 5, S).unwrap();
    }
    s.advance(3 * S).unwrap();
    let before = s.rope_state(0).unwrap();
    s.cut(1).unwrap();
    let after = s.rope_state(0).unwrap();
    near(after.paid_m, 5.0 + 7.0 / 5.3 * 2.8, 1e-9);
    near(after.pull_n, before.pull_n, 1e-6);
}
