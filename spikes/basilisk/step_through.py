"""Closed-loop comparison and timing of the two plants, in process and across a pipe."""

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from plant import BasiliskPlant
from talaria_contracts import ThrustCommand, TruthState
from talaria_lab.config import initial_truth, load
from talaria_lab.experiment import execute

ROOT = Path(__file__).parents[2]


def serve():
    """One JSON request per line: the shape a Rust host would talk to."""
    _, vehicle = load(ROOT / "scenarios/mars_descent.yaml")
    plant = BasiliskPlant(vehicle, (0, 0, -3.711))
    for line in sys.stdin:
        q = json.loads(line)
        if "reset" in q:
            plant.reset(TruthState(0, *q["reset"]))
            print("{}", flush=True)
        else:
            s = plant.advance(ThrustCommand(q["f"], q["t0"], q["t1"]), q["t1"]).state
            reply = dict(r=s.position_m.tolist(), v=s.velocity_m_s.tolist(), m=s.mass_kg)
            print(json.dumps(reply), flush=True)


def main():
    for name in ("mars_descent", "mars_descent_off_nominal"):
        scenario, vehicle = load(ROOT / f"scenarios/{name}.yaml")
        truth = scenario.truth
        analytic = execute(scenario, vehicle)
        started = time.perf_counter()
        plant = BasiliskPlant(vehicle, truth.gravity_m_s2, truth.thrust_scale)
        basilisk = execute(scenario, vehicle, plant)
        elapsed = time.perf_counter() - started
        n = min(len(r.telemetry["time_s"]) for r in (analytic, basilisk)) - 1
        print(f"{name}: analytic {analytic.outcome}, basilisk {basilisk.outcome}, "
              f"{n} ticks compared, run {elapsed:.2f} s")  # fmt: skip
        for key in ("position_m", "velocity_m_s", "mass_kg"):
            a, b = (np.array(r.telemetry[key][:n]) for r in (analytic, basilisk))
            print(f"   largest {key} difference {np.abs(a - b).max():.2e}")
        print(
            f"   terminal speed {analytic.checks[-1].value:.4f} vs {basilisk.checks[-1].value:.4f}"
        )

    scenario, vehicle = load(ROOT / "scenarios/mars_descent.yaml")
    start = initial_truth(scenario, vehicle)
    child = subprocess.Popen([sys.executable, __file__, "serve"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True)  # fmt: skip

    def ask(message):
        child.stdin.write(json.dumps(message) + "\n")
        child.stdin.flush()
        return json.loads(child.stdout.readline())

    started = time.perf_counter()
    ask({"reset": [start.position_m.tolist(), start.velocity_m_s.tolist(), start.mass_kg]})
    print(f"process start and reset {time.perf_counter() - started:.2f} s")
    times = []
    for k in range(1000):
        t = time.perf_counter()
        ask({"f": [0, 0, 7000], "t0": k * 20_000_000, "t1": (k + 1) * 20_000_000})
        times.append(time.perf_counter() - t)
    child.stdin.close()
    child.wait()
    median, p99 = np.percentile(times, [50, 99]) * 1e6
    print(
        f"round trip per tick across a pipe: median {median:.0f} us, 99th percentile {p99:.0f} us"
    )


if __name__ == "__main__":
    serve() if sys.argv[1:] == ["serve"] else main()
