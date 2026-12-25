"""Campaigns: the draws, the statistics against known answers, and failures kept as results."""

import json

import numpy as np
import pytest
import yaml
from conftest import CASES
from talaria_lab import campaign, cli
from talaria_lab.campaign import Vary, conduct, landing_zone, member, quantile, read, share


@pytest.fixture(scope="module")
def small():
    return read(CASES / "campaign.yaml")


@pytest.fixture(scope="module")
def conducted(small):
    return conduct(*small, jobs=1)


def without_time(document):
    return json.dumps(document, sort_keys=True)


def test_the_answer_does_not_depend_on_how_many_fly_at_once(small, conducted):
    assert without_time(conduct(*small, jobs=3)) == without_time(conducted)


def test_a_run_is_the_same_in_a_longer_campaign_and_on_its_own(small, conducted):
    plan, inputs = small
    longer = plan.model_copy(update={"runs": 1000})
    alone = campaign.fly(member(longer, inputs, 4)[0])
    assert campaign.results(alone) == conducted["runs"][4]["results"]
    assert member(plan, inputs, 0)[1] != member(plan, inputs, 1)[1]
    other = plan.model_copy(update={"seed": 5})
    assert member(other, inputs, 0)[1] != member(plan, inputs, 0)[1]


def test_only_what_is_named_varies_and_the_files_are_left_alone(small):
    plan, inputs = small
    before = json.dumps(inputs)
    mine, drawn = member(plan, inputs, 2)
    assert json.dumps(inputs) == before
    assert mine["scenario"]["initial"]["position_m"][0] == drawn["scenario.initial.position_m.0"]
    mine["scenario"]["initial"]["position_m"][0] = inputs["scenario"]["initial"]["position_m"][0]
    mine["vehicle"]["engine"]["isp_s"] = inputs["vehicle"]["engine"]["isp_s"]
    mine["scenario"]["name"] = inputs["scenario"]["name"]
    assert mine == inputs


def test_draws_have_the_spread_asked_for():
    random = np.random.default_rng(0)
    normal = [Vary(normal=3).draw(random) for _ in range(5000)]
    flat = [Vary(uniform=3).draw(random) for _ in range(5000)]
    assert np.std(normal) == pytest.approx(3, rel=0.03)
    assert max(np.abs(flat)) <= 3 and np.std(flat) == pytest.approx(3 / 3**0.5, rel=0.03)


def test_a_run_that_cannot_be_posed_is_counted_as_a_failure(small):
    plan, inputs = small
    wild = plan.model_copy(update={"vary": {"vehicle.engine.isp_s": Vary(uniform=2000)}, "runs": 8})
    document = conduct(wild, inputs, jobs=1)
    outcomes = [r["outcome"] for r in document["runs"]]
    assert "impossible_input" in outcomes and "target_reached" in outcomes
    assert document["summary"]["runs"] == 8
    assert document["summary"]["passed"] == sum(r["passed"] for r in document["runs"]) < 8
    assert (
        sum(f["runs"] for f in document["summary"]["failures"]) == 8 - document["summary"]["passed"]
    )
    # Even the runs that never flew count against it.
    assert document["summary"]["pass_rate"]["value"] == document["summary"]["passed"] / 8


def test_a_crash_in_guidance_is_a_result(small, monkeypatch):
    def broken(inputs):
        raise RuntimeError("boom")

    monkeypatch.setattr(campaign, "fly", broken)
    row, _ = campaign.one(*small, 0, None)
    assert row["outcome"] == "error" and "boom" in row["reason"] and not row["passed"]


@pytest.mark.parametrize(
    "path", ["scenario.initial.position_m.7", "scenario.nothing", "vehicle.id", "scenario.name"]
)
def test_varying_what_is_not_a_number_is_refused_before_flying(tmp_path, path):
    document = yaml.safe_load((CASES / "campaign.yaml").read_text())
    document |= {"scenario": str(CASES / "descent.yaml"), "vary": {path: {"normal": 1}}}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(document))
    with pytest.raises(ValueError, match="nothing called|not a number"):
        read(tmp_path / "c.yaml")


def test_other_problems_can_vary_too(tmp_path):
    document = yaml.safe_load((CASES / "campaign.yaml").read_text())
    document |= {"scenario": str(CASES / "rendezvous.yaml"), "runs": 2}
    text = (CASES / "rendezvous.yaml").read_text()
    first = next(k for k in yaml.safe_load(text) if k == "initial")
    kept = yaml.safe_load(text)[first]
    name, value = next((k, v) for k, v in kept.items() if isinstance(v, list))
    assert isinstance(value[0], int | float)
    document["vary"] = {f"scenario.initial.{name}.0": {"normal": 1}}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(document))
    done = conduct(*read(tmp_path / "c.yaml"), jobs=1)
    assert done["summary"]["runs"] == 2 and done["summary"]["landing_zone"] is None


# --- Statistics, against known answers -------------------------------------------------


def test_wilson_interval_matches_the_textbook():
    # Newcombe 1998, table I, method 3.
    for passed, runs, low, high in [(81, 263, 0.2553, 0.3662), (15, 148, 0.0624, 0.1605)]:
        s = share(passed, runs)
        assert (s["low"], s["high"]) == pytest.approx((low, high), abs=5e-5)
    assert share(20, 20)["low"] == pytest.approx(0.8389, abs=5e-5)


def test_quantile_intervals_hold_the_truth_as_often_as_they_say():
    random = np.random.default_rng(0)
    for q in (0.05, 0.5, 0.95):
        truth = -np.log(1 - q)
        held = 0
        for _ in range(1000):
            x = quantile(random.exponential(size=100), q)
            low = -np.inf if x["low"] is None else x["low"]
            high = np.inf if x["high"] is None else x["high"]
            held += low <= truth <= high
        assert held >= 935, q


def test_too_few_runs_leave_a_tail_open():
    x = quantile(np.arange(10.0), 0.95)
    assert x["high"] is None and x["low"] is not None


def test_landing_zones_hold_the_next_landing_as_often_as_they_say():
    """From few landings of a lopsided, tilted spread: the case a plain ellipse gets wrong."""
    random = np.random.default_rng(0)
    shape = np.array([[3.0, 0.0], [2.0, 0.5]])
    held, tries = np.zeros(3), 2000
    for _ in range(tries):
        *known, new = random.normal(size=(9, 2)) @ shape.T + [10, -4]
        zone = landing_zone(np.array(known))
        for i, e in enumerate(zone["ellipses"]):
            turn, (a, b) = np.radians(e["angle_deg"]), e["semi_axes_m"]
            x, y = new - zone["centre_m"]
            along, across = x * np.cos(turn) + y * np.sin(turn), y * np.cos(turn) - x * np.sin(turn)
            held[i] += (along / a) ** 2 + (across / b) ** 2 <= 1
    assert held / tries == pytest.approx([0.5, 0.95, 0.99], abs=0.03)


def test_no_zone_is_drawn_from_too_little():
    assert landing_zone(np.zeros((2, 2))) is None
    assert landing_zone(np.zeros((9, 2))) is None


def test_bands_are_quantiles_across_runs(conducted):
    bands = conducted["bands"]
    start = [r["drawn"]["scenario.initial.position_m.0"] for r in conducted["runs"]]
    at_start = [line[0] for line in bands["signals"]["position_m.0"]]
    assert at_start == pytest.approx(np.quantile(start, bands["quantiles"]))
    assert all(len(line) == len(bands["time_s"]) for line in bands["signals"]["mass_kg"])


# --- The command ------------------------------------------------------------------------


def test_the_command_writes_a_campaign_and_one_run_of_it(tmp_path, capsys):
    file = str(CASES / "campaign.yaml")
    assert cli.main(["campaign", file, "--runs", "4", "--jobs", "2", "--out", str(tmp_path)]) == 0
    assert "4 of 4 passed, 100.0% (95% interval 51.0%" in capsys.readouterr().out
    folder = next(tmp_path.glob("small-*"))
    written = {f.name for f in folder.iterdir()}
    assert written == {"campaign.json", "manifest.json", "plots.png", "runs.csv"}
    assert len((folder / "runs.csv").read_text().splitlines()) == 5
    assert cli.main(["campaign", file, "--only", "2", "--out", str(tmp_path)]) == 0
    assert next(tmp_path.glob("small_2-*/run.json"))


def test_too_low_a_pass_rate_fails_the_command(tmp_path):
    document = yaml.safe_load((CASES / "campaign.yaml").read_text())
    document |= {"scenario": str(CASES / "descent.yaml"), "runs": 3, "required_pass_rate": 0.9}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(document))
    # Three passes of three do not show nine in ten.
    args = ["campaign", str(tmp_path / "c.yaml"), "--jobs", "1", "--out", str(tmp_path)]
    assert cli.main(args) == 1


def descents(random, runs, times):
    """Straight descents at a slant: spread twice as far one way across the path as the other, and
    early or late by far more."""
    along = np.array([0.6, 0.0, -0.8])
    wide, narrow = np.array([0.0, 1.0, 0.0]), np.array([0.8, 0.0, 0.6])
    a, b, late = (
        random.normal(size=(3, runs, 1, 1)) * np.array([2.0, 1.0, 30.0])[:, None, None, None]
    )
    return 50 * times[None, :, None] * along + a * wide + b * narrow + late * along


def test_a_tube_holds_the_next_run_as_often_as_it_says():
    """Being early or late is not being off the path, however large."""
    random, times = np.random.default_rng(0), np.linspace(0, 4, 5)
    held, tries = np.zeros(2), 800
    for _ in range(tries):
        *known, new = descents(random, 10, times)
        tubes = campaign.corridor(times, np.array(known))
        for i, tube in enumerate(tubes["tubes"]):
            major, minor = np.array(tube["semi_axes_m"][2])
            off = new[2] - tubes["centre_m"][2]
            held[i] += (off @ major / (major @ major)) ** 2 + (
                off @ minor / (minor @ minor)
            ) ** 2 <= 1
    assert held / tries == pytest.approx([0.5, 0.95], abs=0.04)


def test_a_tube_has_the_shape_of_the_spread():
    times = np.linspace(0, 4, 5)
    tubes = campaign.corridor(times, descents(np.random.default_rng(1), 4000, times))
    major, minor = np.array(tubes["tubes"][1]["semi_axes_m"][2])
    # For very many runs the 95% ellipse reaches 2.448 standard deviations.
    assert np.abs(major) == pytest.approx([0, 2 * 2.448, 0], abs=0.25)
    assert np.abs(minor) == pytest.approx([0.8 * 2.448, 0, 0.6 * 2.448], abs=0.25)
    assert tubes["tubes"][1]["inside"] == pytest.approx(0.95, abs=0.01)


def test_a_tube_ends_when_most_runs_have():
    times = np.linspace(0, 4, 5)
    paths = descents(np.random.default_rng(1), 10, times)
    paths[:6, 3:] = np.nan
    assert campaign.corridor(times, paths)["time_s"] == [0, 1, 2]
    assert campaign.corridor(times, paths[:2]) is None


def test_a_campaign_records_its_corridor(conducted):
    tubes = conducted["corridor"]
    start = [r["drawn"]["scenario.initial.position_m.0"] for r in conducted["runs"]]
    assert tubes["centre_m"][0] == pytest.approx([np.mean(start), -30, 200])
    assert all(len(t["semi_axes_m"]) == len(tubes["time_s"]) for t in tubes["tubes"])
