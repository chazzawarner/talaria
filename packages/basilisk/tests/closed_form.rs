//! Against answers worked out by hand.

use std::thread;

use talaria_basilisk::{Error, Event, PointMass, STANDARD_GRAVITY_M_S2, State, Vehicle};

const S: u64 = 1_000_000_000;
const G: f64 = 3.711;
const VEHICLE: Vehicle = Vehicle {
    dry_mass_kg: 1000.0,
    min_thrust_n: 1000.0,
    max_thrust_n: 22_000.0,
    isp_s: 300.0,
    thrust_scale: 1.0,
};

fn lander(height: f64, mass_kg: f64) -> PointMass {
    let state = State {
        time_ns: 5,
        position_m: [0.0, 0.0, height],
        velocity_m_s: [3.0, -4.0, 0.0],
        mass_kg,
    };
    PointMass::new(VEHICLE, [0.0, 0.0, -G], state).unwrap()
}

fn close(got: f64, expected: f64, tolerance: f64) {
    assert!(
        (got - expected).abs() <= tolerance,
        "{got} is not {expected} within {tolerance}"
    );
}

#[test]
fn free_fall() {
    let end = lander(5000.0, 1800.0)
        .advance([0.0; 3], 40 * S + 5)
        .unwrap();
    assert_eq!((end.event, end.state.time_ns), (Event::None, 40 * S + 5));
    close(end.state.position_m[0], 120.0, 1e-9);
    close(end.state.position_m[2], 5000.0 - 0.5 * G * 1600.0, 1e-8);
    close(end.state.velocity_m_s[2], -40.0 * G, 1e-10);
    assert_eq!(end.state.mass_kg, 1800.0);
}

#[test]
fn rocket_equation() {
    let end = lander(100.0, 1800.0)
        .advance([0.0, 0.0, 12_000.0], 40 * S + 5)
        .unwrap();
    let exhaust = 300.0 * STANDARD_GRAVITY_M_S2;
    let mass = 1800.0 - 12_000.0 / exhaust * 40.0;
    close(end.state.mass_kg, mass, 1e-9);
    close(
        end.state.velocity_m_s[2],
        exhaust * (1800.0 / mass).ln() - G * 40.0,
        1e-8,
    );
}

#[test]
fn contact_is_found_to_the_nanosecond_and_can_be_flown_on_from() {
    let mut l = lander(100.0, 1800.0);
    let hit = l.advance([0.0; 3], 100 * S).unwrap();
    assert_eq!(hit.event, Event::GroundContact);
    close(
        (hit.state.time_ns - 5) as f64 * 1e-9,
        (200.0 / G).sqrt(),
        1.5e-9,
    );
    assert!((-1e-7..=0.0).contains(&hit.state.position_m[2]));
    assert_eq!(l.state(), hit.state);
    // Another force, so that time Basilisk spent beyond the ground would show.
    let up = [0.0, 0.0, 20_000.0];
    let later = hit.state.time_ns + S / 10;
    let mut fresh = PointMass::new(VEHICLE, [0.0, 0.0, -G], hit.state).unwrap();
    assert_eq!(l.advance(up, later), fresh.advance(up, later));
}

#[test]
fn an_empty_tank_stops_the_engine_and_the_lander_falls() {
    let mut l = lander(5000.0, 1010.0);
    let out = l.advance([0.0, 0.0, 22_000.0], 10 * S).unwrap();
    assert_eq!(
        (out.event, out.state.mass_kg),
        (Event::PropellantExhausted, 1000.0)
    );
    let flow = 22_000.0 / (300.0 * STANDARD_GRAVITY_M_S2);
    close((out.state.time_ns - 5) as f64 * 1e-9, 10.0 / flow, 1.5e-9);
    let after = l
        .advance([0.0, 0.0, 22_000.0], out.state.time_ns + S)
        .unwrap();
    assert_eq!(
        (after.event, after.applied_force_n),
        (Event::None, [0.0; 3])
    );
    close(
        after.state.velocity_m_s[2],
        out.state.velocity_m_s[2] - G,
        1e-9,
    );
}

#[test]
fn engine_limits_and_a_weak_engine() {
    for (asked, got) in [
        (50_000.0, 22_000.0),
        (10.0, 1000.0),
        (9000.0, 9000.0),
        (0.0, 0.0),
    ] {
        let out = lander(500.0, 1800.0).advance([0.0, 0.0, asked], S).unwrap();
        close(out.applied_force_n[2], got, 1e-9);
        assert_eq!(out.saturated, asked != got);
    }
    let weak = Vehicle {
        thrust_scale: 0.9,
        ..VEHICLE
    };
    let start = lander(500.0, 1800.0).state();
    let out = PointMass::new(weak, [0.0, 0.0, -G], start)
        .unwrap()
        .advance([0.0, 0.0, 9000.0], S + 5);
    let out = out.unwrap();
    close(out.applied_force_n[2], 8100.0, 1e-9);
    close(
        1800.0 - out.state.mass_kg,
        9000.0 / (300.0 * STANDARD_GRAVITY_M_S2),
        1e-9,
    );
}

#[test]
fn nonsense_is_refused() {
    let mut l = lander(100.0, 1800.0);
    assert_eq!(l.advance([0.0; 3], 5), Err(Error::NotInFuture));
    assert!(matches!(
        l.advance([f64::NAN, 0.0, 0.0], S),
        Err(Error::Invalid(_))
    ));
    let light = State {
        mass_kg: 999.0,
        ..l.state()
    };
    assert!(PointMass::new(VEHICLE, [0.0, 0.0, -G], light).is_err());
    assert!(PointMass::new(VEHICLE, [0.0; 3], l.state()).is_err());
}

#[test]
fn simulations_on_many_threads_do_not_disturb_each_other() {
    let fly = || {
        let mut l = lander(300.0, 1800.0);
        (1..200)
            .map(|k| l.advance([0.0, 0.0, 5000.0], k * S / 50 + 5).unwrap())
            .last()
    };
    let alone = fly();
    let handles: Vec<_> = (0..8)
        .map(|_| thread::spawn(move || (0..20).map(|_| fly()).collect::<Vec<_>>()))
        .collect();
    for h in handles {
        assert!(h.join().unwrap().iter().all(|end| *end == alone));
    }
}
