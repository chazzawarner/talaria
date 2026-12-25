import csv
import io
import json
import zipfile

import numpy as np
import pytest
from conftest import descent_case
from talaria_lab import cli, execute, export, load, save


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("export")
    names = ("least_fuel", "infeasible")
    runs = [save(execute(*descent_case(n)), tmp / "runs") for n in names]
    export(runs, tmp / "out.zip")
    with zipfile.ZipFile(tmp / "out.zip") as z:
        z.extractall(tmp / "unpacked")
    return tmp, [tmp / "unpacked" / r.name for r in runs]


def table(path):
    return list(csv.DictReader(io.StringIO(path.read_text())))


def test_csv_matches_the_record_exactly(bundle):
    _, (flown, _) = bundle
    record = json.loads((flown / "run.json").read_text())
    rows = table(flown / "telemetry.csv")
    for i, axis in enumerate(("east", "north", "up")):
        exported = [float(r[f"position_{axis}_m"]) for r in rows]
        np.testing.assert_array_equal(exported, np.array(record["telemetry"]["position_m"])[:, i])
    assert [float(r["mass_kg"]) for r in rows] == record["telemetry"]["mass_kg"]


def test_exported_plan_can_be_flown_from_the_csv_alone(bundle):
    """The export is complete enough to rebuild the plan's velocity from its controls."""
    _, (flown, _) = bundle
    rows, axes = table(flown / "plan.csv"), ("east", "north", "up")
    assert rows[-1]["thrust_accel_start_up_m_s2"] == ""

    def column(name, unit, part):
        return np.array([[float(r[f"{name}_{a}_{unit}"]) for a in axes] for r in part])

    t = np.array([float(r["time_s"]) for r in rows])
    v = column("velocity", "m_s", rows)
    mean = (column("thrust_accel_start", "m_s2", rows[:-1])
            + column("thrust_accel_end", "m_s2", rows[:-1])) / 2  # fmt: skip
    steps = (mean + [0, 0, -3.711]) * np.diff(t)[:, None]
    np.testing.assert_allclose(v[0] + np.cumsum(steps, axis=0), v[1:], atol=1e-6)


def test_exported_inputs_repeat_the_run(bundle):
    _, (flown, _) = bundle
    record = json.loads((flown / "run.json").read_text())
    assert execute(*load(flown / "scenario.yaml")).telemetry == record["telemetry"]


def test_report_says_what_was_simulated_and_whether_it_failed(bundle):
    _, (flown, refused) = bundle
    text = (flown / "report.md").read_text()
    assert "all checks passed" in text and "v' = g + F/m" in text and "no atmosphere" in text
    text = (refused / "report.md").read_text()
    assert "**did not pass**" in text and "nothing was flown" in text
    assert not (refused / "telemetry.csv").exists()


def test_summary_covers_every_run(bundle):
    tmp, runs = bundle
    rows = table(tmp / "unpacked" / "summary.csv")
    assert [r["run"] for r in rows] == [r.name for r in runs]
    assert [r["passed"] for r in rows] == ["1", "0"]


def test_export_never_overwrites(bundle):
    tmp, _ = bundle
    before = (tmp / "out.zip").read_bytes()
    runs = [str(p) for p in (tmp / "runs").iterdir()]
    assert cli.main(["export", *runs, "--out", str(tmp / "out.zip")]) == 2
    assert (tmp / "out.zip").read_bytes() == before


def test_the_report_says_when_navigation_was_wrong(tmp_path):
    scenario, vehicle = descent_case()
    errors = dict(seed=3, noise=dict(position_m=0.2), bias=dict(velocity_m_s=0.01))
    noisy = type(scenario).model_validate(
        scenario.model_dump(by_alias=True) | dict(navigation=errors)
    )
    runs = [save(execute(s, vehicle), tmp_path / "runs") for s in (scenario, noisy)]
    export(runs, tmp_path / "out.zip")
    with zipfile.ZipFile(tmp_path / "out.zip") as z:
        reports = [z.read(f"{r.name}/report.md").decode() for r in runs]
    assert "ideal navigation" in " ".join(reports[0].split())
    assert "ideal" not in reports[1]
    assert "0.2 m" in reports[1] and "0.01 m/s" in reports[1]
