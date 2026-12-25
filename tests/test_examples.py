"""The scenarios people are given, flown whole. Nightly, or with `pytest -m example`.

They show that Talaria does what its documents say. What Talaria is made of is tested on the small
flights in tests/cases/, so a scenario may be as long as its mission.
"""

import numpy as np
import pytest
import yaml
from conftest import ROOT
from scipy.integrate import solve_ivp
from scipy.spatial.transform import Rotation
from talaria_contracts import (
    MARS_LOCAL_ENU,
    Capability,
    FlatGravityPointMass,
    NavigationState,
    PathConstraints,
    PoweredDescentProblem,
)
from talaria_gfold import GFoldGuidance
from talaria_lab import campaign, cli
from talaria_lab.config import load
from talaria_lab.experiment import execute
from talaria_lab.problems import solve
from talaria_lab.verification import constraint_checks, propagation_checks
from test_basilisk import compare

SCENARIOS = ROOT / "scenarios"
MEANT_TO_FAIL = {
    "mars_descent_infeasible": "guidance_failed",
    "mars_touchdown_tips_over": "tipped_over",
    "docking_too_fast": "not_captured",
    "crew_dragon_off_centre": "not_captured",
    "starship_engine_out": "missed_the_arms",
    "starship_refuelling_unsettled": "drew_gas",
    "artemis_iii_orion_not_told": "lost_attitude",
    "clearspace_1_too_fast": "held_askew",
    "perseverance_let_go_too_soon": "dropped_the_rover",
}
NAMES = sorted(p.stem for p in SCENARIOS.glob("*.yaml"))


def read(name):
    return yaml.safe_load((SCENARIOS / f"{name}.yaml").read_text())


@pytest.mark.parametrize("name", NAMES)
def test_it_is_still_a_valid_scenario(name):
    """Not flown, so quick enough for every push."""
    assert cli.main(["validate", str(SCENARIOS / f"{name}.yaml")]) == 0


@pytest.mark.example
@pytest.mark.parametrize("name", NAMES)
def test_it_ends_as_it_should(name):
    landing = read(name)["schema"] == "talaria.scenario/1"
    run = execute(*load(SCENARIOS / f"{name}.yaml")) if landing else solve(read(name))
    assert run.passed == (name not in MEANT_TO_FAIL), [c for c in run.checks if not c.passed]
    if not run.passed:
        assert run.outcome == MEANT_TO_FAIL[name]


@pytest.mark.example
def test_time_search_finds_the_published_optimum():
    """The feasible window with 400 kg is about 1 s wide inside a 40 s search range."""
    run = execute(*load(SCENARIOS / "blackmore2010_case1.yaml"))
    assert run.problem.final_time_s == pytest.approx(78.4, abs=1.0)


@pytest.mark.example
@pytest.mark.parametrize("name, cost", [("case1", 0.10610), ("case3", 0.29735)])
def test_rendezvous_costs_what_was_published(name, cost):
    record = solve(read(f"carter1991_{name}"))
    unit = 1000 * record.scenario.orbit.mean_motion_rad_s
    assert record.results["fuel_m_s"] / unit == pytest.approx(cost, abs=1e-5)


@pytest.mark.example
@pytest.mark.parametrize(
    "name",
    ["mars_descent", "mars_descent_min_fuel", "mars_descent_off_nominal", "blackmore2010_case1"],
)
def test_both_plants_agree_over_a_whole_descent(name):
    compare(*load(SCENARIOS / f"{name}.yaml"))


@pytest.mark.example
def test_filling_a_starship_costs_and_settles_as_plain_sums_say():
    """None of these are published. docs/starship-refuelling.md says what they are for."""
    record = solve(read("starship_refuelling"))
    r, log = record.results, {k: np.array(v) for k, v in record.telemetry.items()}
    t, stack = log["time_s"], record.scenario.stack
    # A push of mass times acceleration, at 70 s of impulse, by engines set 10 degrees off.
    kg = np.interp(r["transferring_starts_s"], t, log["chaser_propellant_kg"].sum(axis=1))
    kg += np.interp(r["transferring_starts_s"], t, log["target_propellant_kg"].sum(axis=1)) + 308e3
    lasts = r["finishing_starts_s"] - r["transferring_starts_s"]
    speed = 70 * 9.80665 * 0.985
    burnt = kg * (1 - np.exp(-stack.settling_m_s2 * lasts / speed))
    assert r["transferring_used_kg"] == pytest.approx(burnt, rel=0.02)
    # The way in settles the tanker. It climbs at 0.2 m/s and pushes forward so as not to fall
    # behind, by twice the orbit's rate times its climb. Its liquid is left behind.
    rate = (3.986004418e14 / 6.728e6**3) ** 0.5
    deep = log["chaser_propellant_kg"][:, 0] / (1141 * np.pi * 4.5**2)
    clear = log["chaser_liquid_m"][:, 0] - deep / 2 - 6
    landed = t[np.flatnonzero(clear < 0.05)[0]]
    climbs_from = r["approach_starts_s"] + 0.2 / 0.005 / 2  # half way through gathering speed
    assert landed - climbs_from == pytest.approx((2 * clear[0] / (2 * rate * 0.2)) ** 0.5, rel=0.05)


@pytest.mark.example
def test_orion_sinks_into_the_ring_as_a_spring_and_a_damper_would_have_it():
    """Two masses, one spring, one damper: any textbook. docs/artemis-iii.md says what it is for."""
    r = solve(read("artemis_iii_docking")).results
    reduced = 22200 * 174000 / (22200 + 174000)
    rate = (3000 / reduced) ** 0.5
    ratio = 6300 / (2 * (3000 * reduced) ** 0.5)
    late = ratio / (1 - ratio**2) ** 0.5 * np.arccos(ratio)
    deepest = r["contact_closing_m_s"] / rate * np.exp(-late)
    assert r["peak_stroke_m"] == pytest.approx(deepest, rel=0.02)


@pytest.mark.example
def test_an_orion_that_is_not_told_swings_the_pair_as_one_equation_says():
    """Turning about the vertical only: pushes sized for Orion alone, on the inertia of the two, and
    the orbit's pull back towards the path."""
    record = solve(read("artemis_iii_orion_not_told"))
    log = {k: np.array(v) for k, v in record.telemetry.items()}
    late = log["time_s"] >= record.results["pair_turning_starts_s"]
    t = log["time_s"][late] - log["time_s"][late][0]
    turns = Rotation.from_quat(log["target_quaternion"][late], scalar_first=True)
    yaw = turns.as_rotvec(degrees=True)[:, 2]
    alone, long, apart = 149960, 3.40e6 + 61600, 33.1 + 4.784
    pair = alone + 4.47e7 + 22200 * 174000 / 196200 * apart**2
    orbit = 3.986004418e14 / 6759600**3
    ramp, lasts = 100.0, 400.0  # to reach 0.05 deg/s, and to turn 15 deg

    def order(u):
        up, down = np.minimum(u, ramp), np.maximum(u - (lasts - ramp), 0)
        at = 0.0005 * up**2 / 2 + 0.05 * np.maximum(u - ramp, 0) - 0.0005 * down**2 / 2
        push = 0.0005 * (float(u < ramp) - float(u > lasts - ramp)) if np.ndim(u) == 0 else None
        return at, 0.0005 * (up - down), push

    def swing(time, state):
        at, speed, push = order(min(time, lasts))
        told = 0.2**2 * (at - state[0]) + 2 * 0.2 * (speed - state[1]) + push * (time < lasts)
        back = np.degrees(orbit * np.sin(2 * np.radians(state[0])) / 2) * (pair - long) / pair
        return [state[1], alone / pair * told - back]

    start = [yaw[0], (yaw[2] - yaw[0]) / (t[2] - t[0])]
    by_hand = solve_ivp(swing, (0, t[-1]), start, t_eval=t, max_step=1).y[0]
    assert np.sqrt(np.mean((yaw - by_hand) ** 2)) < 0.2
    swung = np.abs(by_hand - order(np.minimum(t, lasts))[0]).max()
    assert record.results["worst_pair_error_deg"] == pytest.approx(swung, rel=0.03)
    assert swung > 5  # the limit it breaks


# Seconds each phase of Perseverance's landing lasted, the height it began at, and propellant used,
# from the as-flown timeline and the powered guidance paper: docs/perseverance.md. Those that the
# scenario sets are left out here.
FLOWN = {
    "constant_velocity": (4.24, 254.3, 13.4),
    "constant_deceleration": (5.89, 118.6, 45.6),
    "throttle_down": (2.53, 21.7, 7.8),
    "ready": (7.59, 13.4, 22.5),
}


@pytest.fixture(scope="module")
def perseverance():
    record = solve(read("perseverance"))
    return record, {k: np.array(v) for k, v in record.telemetry.items()}


@pytest.mark.example
def test_perseverance_lands_as_it_did(perseverance):
    record, log = perseverance
    r, t = record.results, log["time_s"]
    names = [k.removesuffix("_starts_s") for k in r if k.endswith("_starts_s")]
    for name, (lasts, height, used) in FLOWN.items():
        begins, ends = (r[f"{n}_starts_s"] for n in (name, names[names.index(name) + 1]))
        assert ends - begins == pytest.approx(lasts, abs=0.7), name
        assert np.interp(begins, t, log["position_m"][:, 2]) == pytest.approx(height, abs=2.5), name
        assert r[f"{name}_used_kg"] == pytest.approx(used, rel=0.12), name
    assert r["approach_used_kg"] == pytest.approx(167.5, rel=0.05)
    divert = t < r["constant_velocity_starts_s"]
    assert log["lean_deg"][divert].max() == pytest.approx(38.9, abs=2)
    assert r["touch_sink_m_s"] == pytest.approx(0.766, abs=0.05)
    assert r["touch_drift_m_s"] < 0.0376


@pytest.mark.example
def test_perseverance_could_have_diverted_on_less(perseverance):
    """The least propellant from the same start to the same end of the divert, the mass of the two
    being pushed by all eight engines at their best impulse."""
    record, log = perseverance
    t, engines = log["time_s"], record.scenario.stage.engines
    i, j = (
        np.searchsorted(t, record.results[f"{n}_starts_s"])
        for n in ("approach", "constant_velocity")
    )
    up = engines.pushes[:, 2].sum()

    def least(final_s):
        problem = PoweredDescentProblem(
            NavigationState(
                0, log["position_m"][i], log["velocity_m_s"][i], log["mass_kg"][i] + 1025,
                MARS_LOCAL_ENU,
            ),
            log["position_m"][j], log["velocity_m_s"][j], final_s,
            Capability(688.2 + 1025, engines.least_n * up, engines.most_n * up, 227.3 * up / 8),
            FlatGravityPointMass(np.array([0, 0, -3.715])), PathConstraints(max_tilt_deg=45),
        )  # fmt: skip
        solution = GFoldGuidance(intervals=60).solve(problem)
        path = solution.trajectory
        assert all(
            c.passed for c in constraint_checks(problem, path) + propagation_checks(problem, path)
        )
        return solution.diagnostics.metrics["fuel_kg"]

    used = log["mass_kg"][i] - log["mass_kg"][j]
    assert used - least(t[j] - t[i]) == pytest.approx(13, abs=2)  # in the same time
    assert used - least(24.0) == pytest.approx(24, abs=2)  # in the best


@pytest.mark.example
@pytest.mark.parametrize("window_s, outcome", [(1.5, "landed"), (0.5, "dropped_the_rover")])
def test_a_long_look_forgives_a_watch_that_starts_too_soon(window_s, outcome):
    scenario = read("perseverance_let_go_too_soon")
    scenario["flight"]["watch"]["window_s"] = window_s
    assert solve(scenario).outcome == outcome


@pytest.mark.example
def test_a_slope_of_thirty_degrees_tips_the_rover():
    scenario = read("perseverance")
    del scenario["reference"]
    scenario["ground"]["slope_deg"] = 30
    record = solve(scenario)
    assert record.outcome == "tipped_over"
    assert record.results["left_in_bridles_n"] > 1000  # it was let go before it stood


def solid(mass_kg, radius_m, length_m):
    across = mass_kg * (3 * radius_m**2 + length_m**2) / 12
    return mass_kg * radius_m**2 / 2, across


def seen_from(log, k):
    """The target's centre of mass and its turn, in the servicer's axes."""
    own = Rotation.from_quat(log["chaser_quaternion"][k], scalar_first=True).inv()
    turn = own * Rotation.from_quat(log["target_quaternion"][k], scalar_first=True)
    return -own.apply(log["chaser_position_m"][k]), turn


@pytest.mark.example
@pytest.mark.parametrize("name", ["clearspace_1_proba_1", "clearspace_1_too_fast"])
def test_a_servicer_beside_a_tumbling_craft_pushes_and_drifts_as_plain_sums_say(name):
    s = read(name)
    run = solve(s)
    log = {k: np.array(v) for k, v in run.telemetry.items()}
    t, let_go, touched = log["time_s"], run.results["enclosing_starts_s"], run.results["touched_s"]

    # On the last of the way in: the push that keeps a mass going round with the target, in axes
    # that turn with it. Inward, for the turning of those axes, and across, for moving in them.
    spin = log["chaser_omega_rad_s"]
    out = -np.array([seen_from(log, k)[0] for k in range(len(t))])
    needs = s["chaser"]["mass_kg"] * (
        np.cross(spin, np.cross(spin, out))
        + np.cross(np.gradient(spin, t, axis=0), out)
        + 2 * np.cross(spin, np.gradient(out, t, axis=0))
    )
    jets = s["chaser"]["thrusters"]
    ways = np.array([jet["exhaust"] for jet in jets["layout"]])
    gave = -log["thruster_share"] @ (
        jets["thrust_n"] * ways / np.linalg.norm(ways, axis=1)[:, None]
    )
    late = (t > let_go - 20) & (t <= let_go)
    needed = needs[late].mean(axis=0)
    miss = np.linalg.norm(gave[late].mean(axis=0) - needed)
    assert miss < 0.02 * np.linalg.norm(needed)

    # Then nothing pushes: each goes straight on and keeps turning, until the first touch.
    k0, k = np.flatnonzero(t >= let_go)[0], np.flatnonzero(t < touched)[-1]
    at, turn = seen_from(log, k0)
    w, dt = spin[k0], t[k] - t[k0]
    moves = np.cross(w, at) - [run.results["trigger_closing_m_s"], 0, 0]
    its_spin = Rotation.from_rotvec(turn.apply(log["target_omega_rad_s"][k0]) * dt)
    middle = at + moves * dt - (its_spin * turn).apply(s["target"]["centre_of_mass_m"])
    sideways = np.hypot(*Rotation.from_rotvec(-w * dt).apply(middle)[1:])
    # The arms swing in meanwhile, which moves the craft that carries them a little.
    assert log["lateral_m"][k] == pytest.approx(sideways, rel=0.15)


@pytest.mark.example
@pytest.mark.parametrize("change", [{"steers_while_enclosing": True}, {"speed_m_s": 0.01}])
def test_a_faster_tumble_is_caught_by_steering_longer_or_by_coming_in_slower(change):
    s = read("clearspace_1_too_fast")
    s["flight"] |= change
    s["truth"] |= {"contact_step_us": 2000, "give_up_s": 600}
    run = solve(s)
    assert run.outcome == "captured" and run.passed, [c for c in run.checks if not c.passed]


@pytest.mark.parametrize("name", ["docking", "docking_too_fast"])
def test_craft_are_drawn_at_a_size_that_fits_their_inertia(name):
    for craft in (read(name)["chaser"], read(name)["target"]):
        size = craft["visual"]
        along, across = solid(craft["mass_kg"], size["body_radius_m"], size["body_length_m"])
        np.testing.assert_allclose([along, across, across], craft["inertia_kg_m2"], rtol=0.05)


@pytest.mark.parametrize("name", ["szmuk2018_in_plane", "szmuk2018_out_of_plane"])
def test_the_lander_is_drawn_at_a_size_that_fits_its_inertia(name):
    lander = read(name)["lander"]
    size, mass = lander["visual"], lander["dry_mass_kg"] + lander["propellant_kg"]
    along, across = solid(mass, size["body_radius_m"], size["body_height_m"])
    np.testing.assert_allclose([across, across, along], lander["inertia_kg_m2"], rtol=0.05)


@pytest.mark.example
@pytest.mark.parametrize("path", sorted((ROOT / "campaigns").glob("*.yaml")), ids=lambda p: p.stem)
def test_most_of_a_campaign_passes(path):
    plan, inputs = campaign.read(path)
    done = campaign.conduct(plan.model_copy(update={"runs": 60}), inputs, jobs=2)
    assert done["summary"]["pass_rate"]["low"] > 0.85, done["summary"]["failures"]
