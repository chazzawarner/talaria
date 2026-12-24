"""Fly one scenario many times with some of its numbers varied, and say how often it works.

Works for every problem: any number in a scenario or its vehicle can vary. Each run is found again
from the campaign's seed and the run's number, so any one of them can be flown on its own.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
import multiprocessing
import os
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from scipy import stats

from .config import Positive, Scenario, Vehicle, load_yaml
from .experiment import Run, execute, manifest_of
from .problems import pose
from .record import Record

CAMPAIGN_SCHEMA = "talaria.campaign_record/1"
CONFIDENCE = 0.95
BANDS = (0.05, 0.25, 0.5, 0.75, 0.95)
BAND_TIMES = 201
ELLIPSES = (0.5, 0.95, 0.99)
TUBES = (0.5, 0.95)
TUBE_RINGS = 51
LANDED_BELOW_M = 1.0
Array = NDArray[np.float64]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Vary(_Model):
    """What is added to the value in the file: one of the two."""

    normal: Positive | None = None  # one standard deviation
    uniform: Positive | None = None  # half the width

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.normal is None) == (self.uniform is None):
            raise ValueError("give either normal or uniform")
        return self

    def draw(self, random: np.random.Generator) -> float:
        if self.normal is not None:
            return float(random.normal(0, self.normal))
        assert self.uniform is not None
        return float(random.uniform(-self.uniform, self.uniform))


class Campaign(_Model):
    schema_: Literal["talaria.campaign/1"] = Field(alias="schema")
    name: str = Field(pattern=r"^[a-z0-9_]+$")
    description: str = ""
    scenario: str = Field(description="Path relative to the campaign file")
    runs: Annotated[int, Field(ge=1, le=100_000)]  # how many times to fly it
    seed: Annotated[int, Field(ge=0)] = 0  # the same seed gives the same runs
    # The campaign passes if the lower end of the interval on its pass rate is at least this.
    required_pass_rate: Annotated[float, Field(ge=0, lt=1)] | None = None
    vary: dict[str, Vary] = Field(
        description="Dotted paths, such as scenario.initial.position_m.0 or vehicle.engine.isp_s"
    )


def step(node: Any, part: str, path: str) -> Any:
    key: int | str = int(part) if isinstance(node, list) and part.isdigit() else part
    try:
        node[key]
    except (KeyError, IndexError, TypeError):
        raise ValueError(f"nothing called {path!r}: no {part!r}") from None
    return key


def change(inputs: dict[str, Any], path: str, value: Callable[[Any], Any]) -> Any:
    """Replace what a dotted path leads to. Returns the new value."""
    *parents, last = path.split(".")
    node: Any = inputs
    for part in parents:
        node = node[step(node, part, path)]
    key = step(node, last, path)
    node[key] = value(node[key])
    return node[key]


def read(path: Path) -> tuple[Campaign, dict[str, Any]]:
    """A campaign, and what it varies: a scenario with defaults filled in, and a vehicle if any."""
    campaign = Campaign.model_validate(load_yaml(path))
    file = path.parent / campaign.scenario
    document = load_yaml(file)
    inputs = {}
    if posed := pose(document):
        inputs["scenario"] = posed[1].model_dump(mode="json", by_alias=True)
    else:
        scenario = Scenario.model_validate(document)
        vehicle = Vehicle.model_validate(load_yaml(file.parent / scenario.vehicle))
        inputs["scenario"] = scenario.model_dump(mode="json", by_alias=True)
        inputs["vehicle"] = vehicle.model_dump(mode="json", by_alias=True)
    for name in campaign.vary:

        def number(value: Any, name: str = name) -> Any:
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"{name} is not a number that can vary")
            return value

        change(copy.deepcopy(inputs), name, number)
    return campaign, inputs


def member(campaign: Campaign, inputs: dict[str, Any], index: int) -> tuple[dict[str, Any], Any]:
    """The inputs of one run, and the values that differ from the file."""
    # Spawned from the seed and the number alone, so a run does not depend on how many there are.
    random = np.random.default_rng([campaign.seed, index])
    mine = copy.deepcopy(inputs)
    drawn = {}
    # In name order, so that rearranging the file changes nothing.
    for name, vary in sorted(campaign.vary.items()):

        def moved(value: Any, by: float = vary.draw(random)) -> Any:
            return value + by

        drawn[name] = change(mine, name, moved)
    if mine["scenario"].get("navigation"):
        seed = int(random.integers(2**31))
        drawn["scenario.navigation.seed"] = mine["scenario"]["navigation"]["seed"] = seed
    mine["scenario"]["name"] = f"{campaign.name}_{index}"
    return mine, drawn


def fly(inputs: dict[str, Any]) -> Run | Record:
    if posed := pose(inputs["scenario"]):
        return posed[0].execute(posed[1])
    return execute(
        Scenario.model_validate(inputs["scenario"]), Vehicle.model_validate(inputs["vehicle"])
    )


def results(run: Run | Record) -> dict[str, float]:
    """Headline numbers. Landing's record has none of its own."""
    if isinstance(run, Record):
        return dict(run.results)
    log = run.telemetry
    if not log:
        return {}
    v = log["velocity_m_s"][-1]
    off = np.array(log["position_m"][-1]) - np.array(run.scenario.target.position_m)
    return dict(
        miss_m=float(np.hypot(off[0], off[1])),
        vertical_speed_m_s=float(-v[2]),
        drift_m_s=float(np.hypot(v[0], v[1])),
        propellant_used_kg=log["mass_kg"][0] - log["mass_kg"][-1],
        flight_time_s=log["time_s"][-1],
    )


def _landing(run: Run | Record) -> list[float] | None:
    """Where it came down, from the target. None if it did not, or there is no ground."""
    frame = getattr(run.scenario, "frame", "")
    rows = run.telemetry.get("position_m")
    if not rows or not frame.endswith("_enu"):
        return None
    target = _target(run)
    east, north, up = (float(a - b) for a, b in zip(rows[-1], target, strict=True))
    if isinstance(run, Run) and up > LANDED_BELOW_M:
        return None
    return [east, north]


def _signals(run: Run | Record) -> dict[str, Array]:
    """Every recorded number against time, vectors by component."""
    out = {}
    for name, column in run.telemetry.items():
        rows = np.array(column)
        if rows.dtype.kind not in "fi" or name.endswith("quaternion"):
            continue
        out.update(
            {name: rows}
            if rows.ndim == 1
            else {f"{name}.{i}": rows[:, i] for i in range(rows.shape[1])}
        )
    return out


def one(campaign: Campaign, inputs: dict[str, Any], index: int, times: Array | None) -> Any:
    """Fly one run and keep what the summary needs. Never raises: a crash is a result."""
    mine, drawn = member(campaign, inputs, index)
    row: dict[str, Any] = dict(index=index, drawn=drawn, results={}, landing=None, passed=False)
    try:
        run = fly(mine)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        return row | dict(outcome="impossible_input", reason=f"{where}: {first['msg']}"), None
    except Exception as error:
        return row | dict(outcome="error", reason=f"{type(error).__name__}: {error}"), None
    failed = [c.name for c in run.checks if not c.passed]
    message = ""
    if isinstance(run, Run) and run.solution.trajectory is None:
        message = f"{run.solution.status}: {run.solution.diagnostics.message}"
    row |= dict(
        outcome=run.outcome,
        passed=run.passed,
        reason="" if run.passed else (failed[0] if failed else message or run.outcome),
        results=results(run),
        landing=_landing(run),
    )
    if times is None or not run.telemetry:
        return row, None
    t = np.array(run.telemetry["time_s"], float)
    keep = times <= t[-1]
    sampled = {}
    for name, values in _signals(run).items():
        if name != "time_s" and len(values) == len(t):
            column = np.full(len(times), np.nan)
            column[keep] = np.interp(times[keep], t, values)
            sampled[name] = column
    return row, sampled


def share(successes: int, runs: int) -> dict[str, float]:
    """A pass rate, with Wilson's 95% interval. Three passes out of three is not certainty."""
    low, high = stats.binomtest(successes, runs).proportion_ci(CONFIDENCE, method="wilson")
    return dict(value=successes / runs, low=float(low), high=float(high))


def quantile(values: Array, q: float) -> dict[str, float | None]:
    """A quantile, and an interval from the order of the runs alone, whatever the distribution.

    An end is None where there are too few runs to bound it.
    """
    ordered, n = np.sort(values), len(values)
    tail = (1 - CONFIDENCE) / 2
    # P(at most k runs fall below the true quantile) is binomial.
    low = int(stats.binom.ppf(tail, n, q))
    high = int(stats.binom.ppf(1 - tail, n, q))
    if stats.binom.cdf(low - 1, n, q) > tail:
        low -= 1
    return dict(
        value=float(np.quantile(ordered, q)),
        low=float(ordered[low - 1]) if low >= 1 else None,
        high=float(ordered[high]) if high < n else None,
    )


def _reach(chance: float, n: int) -> float:
    """How far out, in squared standard deviations, the next of n normal points in a plane falls
    with this chance. It allows for the mean and spread being estimated from those n."""
    return float(2 * (n - 1) * (n + 1) / (n * (n - 2)) * stats.f.ppf(chance, 2, n - 2))


def corridor(times: Array, paths: Array) -> dict[str, Any] | None:
    """Tubes round the mean path: at any one time, the next run should be inside with each chance.

    `paths` is runs by times by three, with NaN after a run has ended. Only the spread across the
    direction of travel is counted, since being early or late is not being off the path. It says
    nothing of the chance of staying inside all the way down, which is lower.
    """
    count = np.isfinite(paths[:, :, 0]).sum(axis=0)
    enough = np.flatnonzero(count >= max(3, len(paths) / 2))
    if len(enough) < 2:
        return None
    centre = np.nanmean(paths[:, enough], axis=0)
    along = np.gradient(centre, times[enough], axis=0)
    speed = np.linalg.norm(along, axis=1)
    if speed.max() < 1e-9:
        return None
    rows = np.unique(np.linspace(0, len(enough) - 1, min(TUBE_RINGS, len(enough))).astype(int))
    rings = []
    ahead = along[int(speed.argmax())]
    for i in rows:
        here = paths[:, enough[i]]
        off = here[np.isfinite(here[:, 0])] - centre[i]
        # Hovering has no direction of travel, so the last one stands.
        ahead = along[i] if speed[i] > 1e-3 * speed.max() else ahead
        # Two directions across the path, and how the runs spread along each.
        across = np.linalg.svd(ahead[None])[2][1:]
        flat = off @ across.T
        cov = np.cov(flat.T)
        lengths, turn = np.linalg.eigh(cov)
        axes = (turn * np.sqrt(np.maximum(lengths, 0))).T @ across
        rings.append((axes, flat, cov, len(off)))
    tubes = []
    for chance in TUBES:
        inside = total = 0
        semi = []
        for axes, flat, cov, n in rings:
            scale = _reach(chance, n)
            semi.append((axes[::-1] * math.sqrt(scale)).tolist())
            distance = np.einsum("ij,jk,ik->i", flat, np.linalg.pinv(cov), flat)
            inside, total = inside + int((distance <= scale).sum()), total + n
        tubes.append(dict(chance=chance, semi_axes_m=semi, inside=inside / total))
    return dict(time_s=times[enough[rows]].tolist(), centre_m=centre[rows].tolist(), tubes=tubes)


def _corridor(target: Any, times: Array, sampled: list[Any]) -> dict[str, Any] | None:
    """From the target, as landings are."""
    keys = [f"position_m.{i}" for i in range(3)]
    flown = [np.stack([s[k] for k in keys], axis=1) for s in sampled if s and keys[0] in s]
    if len(flown) < 3:
        return None
    return corridor(times, np.array(flown) - np.array(target))


def _target(run: Run | Record) -> Any:
    return getattr(getattr(run.scenario, "target", None), "position_m", (0.0, 0.0, 0.0))


def landing_zone(points: Array) -> dict[str, Any] | None:
    """Ellipses where the next landing should fall with the given chance, if misses are normal.

    They are wider than the spread of the runs, to allow for estimating it from so few. `inside` is
    the share of these runs each holds, which shows whether the normal shape fits.
    """
    n = len(points)
    if n < 3:
        return None
    centre, cov = points.mean(axis=0), np.cov(points.T)
    if np.linalg.matrix_rank(cov) < 2:
        return None  # all in one place, or in a line
    lengths, axes = np.linalg.eigh(cov)
    off = points - centre
    distance = np.einsum("ij,jk,ik->i", off, np.linalg.inv(cov), off)
    ellipses = []
    for chance in ELLIPSES:
        scale = _reach(chance, n)
        ellipses.append(
            dict(
                chance=chance,
                semi_axes_m=[float(math.sqrt(scale * v)) for v in lengths[::-1]],
                angle_deg=float(np.degrees(np.arctan2(axes[1, 1], axes[0, 1]))),
                inside=float((distance <= scale).mean()),
            )
        )
    # The centre of the runs is itself uncertain by less than this in each direction.
    error = stats.t.ppf((1 + CONFIDENCE) / 2, n - 1) * np.sqrt(np.diag(cov) / n)
    return dict(
        landings=n, centre_m=centre.tolist(), centre_error_m=error.tolist(), ellipses=ellipses
    )


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    reasons: dict[tuple[str, str], list[int]] = {}
    for row in rows:
        if not row["passed"]:
            reasons.setdefault((row["outcome"], row["reason"]), []).append(row["index"])
    numbers = {}
    for name in sorted({k for r in rows for k in r["results"]}):
        values = np.array([r["results"][name] for r in rows if name in r["results"]], float)
        values = values[np.isfinite(values)]
        if len(values):
            numbers[name] = dict(
                runs=len(values),
                mean=float(values.mean()),
                least=float(values.min()),
                most=float(values.max()),
                quantiles={str(q): quantile(values, q) for q in (0.05, 0.5, 0.95)},
            )
    points = np.array([r["landing"] for r in rows if r["landing"]], float).reshape(-1, 2)
    return dict(
        runs=len(rows),
        passed=sum(r["passed"] for r in rows),
        pass_rate=share(sum(r["passed"] for r in rows), len(rows)),
        failures=[
            dict(outcome=o, reason=why, runs=len(which), examples=which[:5])
            for (o, why), which in sorted(reasons.items(), key=lambda kv: -len(kv[1]))
        ],
        results=numbers,
        landing_zone=landing_zone(points),
    )


def _bands(times: Array, sampled: list[dict[str, Array]]) -> dict[str, Any]:
    """Quantiles across the runs still flying at each time. Shown only while most of them are."""
    flying = [s for s in sampled if s]
    if not flying:
        return {}
    signals = {}
    for name in flying[0]:
        rows = np.array([s[name] for s in flying if name in s])
        count = np.isfinite(rows).sum(axis=0)
        enough = count >= max(1, len(rows) / 2)
        q = np.nanquantile(rows[:, enough], BANDS, axis=0)
        signals[name] = [[float(v) for v in line] for line in q]
        length = int(enough.sum())
    return dict(time_s=times[:length].tolist(), quantiles=list(BANDS), signals=signals)


def conduct(campaign: Campaign, inputs: dict[str, Any], jobs: int | None = None) -> dict[str, Any]:
    """Fly every run and summarise them. The answer does not depend on `jobs`."""
    # The undisturbed run sets the times every run is compared at.
    try:
        nominal = fly(copy.deepcopy(inputs))
    except Exception as error:
        raise ValueError(f"the scenario cannot be flown as written: {error}") from error
    times = None
    if nominal.telemetry:
        times = np.linspace(0, 1.1 * nominal.telemetry["time_s"][-1], BAND_TIMES)
    work = [(campaign, inputs, i, times) for i in range(campaign.runs)]
    jobs = min(jobs or max(1, (os.cpu_count() or 2) // 2), campaign.runs)
    if jobs == 1:
        done: Iterable[Any] = [one(*w) for w in work]
    else:
        # A fresh interpreter each: Basilisk and MuJoCo hold state that must not be copied.
        with ProcessPoolExecutor(jobs, multiprocessing.get_context("spawn")) as pool:
            done = list(pool.map(one, *zip(*work, strict=True), chunksize=1))
    rows, sampled = (list(x) for x in zip(*done, strict=True))
    return dict(
        schema=CAMPAIGN_SCHEMA,
        campaign=campaign.model_dump(mode="json", by_alias=True, exclude_none=True),
        problem=nominal.problem_name if isinstance(nominal, Run) else nominal.problem,
        inputs=inputs,
        nominal=dict(
            outcome=nominal.outcome,
            passed=nominal.passed,
            results=results(nominal),
            landing=_landing(nominal),
        ),
        summary=(summary := _summary(rows)),
        enough=campaign.required_pass_rate is None
        or summary["pass_rate"]["low"] >= campaign.required_pass_rate,
        bands=_bands(times, sampled) if times is not None else {},
        corridor=_corridor(_target(nominal), times, sampled) if times is not None else None,
        runs=rows,
    )


def save(document: dict[str, Any], root: Path) -> Path:
    given = json.dumps([document["campaign"], document["inputs"]], sort_keys=True)
    key = hashlib.sha256(given.encode()).hexdigest()[:8]
    out = root / f"{document['campaign']['name']}-{key}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "campaign.json").write_text(json.dumps(document, allow_nan=False))
    (out / "manifest.json").write_text(
        json.dumps(
            manifest_of(
                f"seed {document['campaign']['seed']}, and each run's own number",
                hashlib.sha256(json.dumps(document["runs"], sort_keys=True).encode()).hexdigest(),
            ),
            indent=2,
        )
    )
    drawn = sorted({k for r in document["runs"] for k in r["drawn"]})
    found = sorted({k for r in document["runs"] for k in r["results"]})
    with (out / "runs.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["run", "outcome", "passed", "reason", *drawn, *found]
            + ["landed_east_m", "landed_north_m"]
        )
        for r in document["runs"]:
            writer.writerow(
                [r["index"], r["outcome"], int(r["passed"]), r["reason"]]
                + [r["drawn"].get(k) for k in drawn]
                + [r["results"].get(k) for k in found]
                + (r["landing"] or [None, None])
            )
    return out
