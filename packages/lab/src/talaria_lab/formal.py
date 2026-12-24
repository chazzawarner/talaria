"""Runs the TLA+ model and the Lean checker on a scenario or a run. See `formal/README.md`.

Both programs are optional. Without them the answer is "not run", never a pass.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from talaria_contracts import STANDARD_GRAVITY_M_S2

HOME = Path(__file__).parents[4] / "formal"
CACHE = Path(os.environ.get("TALARIA_CACHE", Path.home() / ".cache" / "talaria"))
TLC = CACHE / "tla2tools-1.7.4.jar"
TLC_URL = "https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar"
TLC_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
ELAN_URL = "https://github.com/leanprover/elan/releases/download/v4.5.0/elan-{}.tar.gz"
ELAN_SHA256 = {
    "aarch64-apple-darwin": "168e74a381e01c4d6d322f04dc72ab08fec416cbfb3aaa7805f209231f61acf6",
    "aarch64-unknown-linux-gnu": "bcbd317af7c5b6a14c55cbaa601045f4bd2513ec36ae38cc0764bd894e270695",
    "x86_64-apple-darwin": "bc2d0b6e303237480fe03080469f758748775a3f84d84c979e6ecce0517f425e",
    "x86_64-unknown-linux-gnu": "797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4",
}
SETUP = "run `talaria verify --setup`"
TIMEOUT_S = 300
RULES = ("InTime", "Checked", "OnTime", "OneAtATime", "GivesUp", "NeverStuck")
SLACK_M = 1e-3  # as the plan's other checks allow
THRUST_SLACK = 1e-5  # of the maximum


@dataclass(frozen=True)
class Evidence:
    question: str
    status: Literal["pass", "fail", "not run"]
    detail: str


class NotRun(Exception):
    pass


# Setting up


def _java() -> str | None:
    """A Java that runs. On a Mac there is always a `java`, which may only say there is none."""
    homes = [os.environ.get("JAVA_HOME"), "/opt/homebrew/opt/openjdk", "/usr/local/opt/openjdk"]
    for path in [*(f"{h}/bin/java" for h in homes if h), shutil.which("java")]:
        if path and Path(path).exists():
            if subprocess.run([path, "-version"], capture_output=True).returncode == 0:
                return path
    return None


def _lake() -> str | None:
    ours = CACHE / "elan" / "bin" / "lake"
    return str(ours) if ours.exists() else shutil.which("lake")


def _lean_environment() -> dict[str, str]:
    elan = CACHE / "elan"
    if not elan.exists():
        return dict(os.environ)
    return os.environ | {
        "ELAN_HOME": str(elan),
        "PATH": f"{elan / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
    }


def _download(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as reply:
        content: bytes = reply.read()
    if hashlib.sha256(content).hexdigest() != sha256:
        raise ValueError(f"{url} is not the file expected")
    return content


def setup() -> None:
    """Fetch TLC and Lean into a folder of our own. Nothing else on the machine changes."""
    CACHE.mkdir(parents=True, exist_ok=True)
    if not TLC.exists():
        print("fetching TLC (2 MB)")
        TLC.write_bytes(_download(TLC_URL, TLC_SHA256))
    if not _lake():
        print("fetching Lean (a 700 MB download, 3.3 GB unpacked)")
        machine = {"arm64": "aarch64"}.get(platform.machine(), platform.machine())
        system = "apple-darwin" if platform.system() == "Darwin" else "unknown-linux-gnu"
        name = f"{machine}-{system}"
        if name not in ELAN_SHA256:
            raise ValueError(f"no Lean installer is known for {name}")
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "elan.tar.gz"
            archive.write_bytes(_download(ELAN_URL.format(name), ELAN_SHA256[name]))
            with tarfile.open(archive) as bundle:
                bundle.extractall(folder, filter="data")
            subprocess.run(
                [f"{folder}/elan-init", "-y", "--no-modify-path", "--default-toolchain", "none"],
                check=True,
                env=os.environ | {"ELAN_HOME": str(CACHE / "elan")},
            )
    subprocess.run(
        [str(_lake()), "build"], cwd=HOME / "checker", check=True, env=_lean_environment()
    )
    if not _java():
        raise ValueError("TLC needs Java 11 or newer, which was not found. Install it, then repeat")


# TLA+: who may steer, and when


def _ticks(document: dict[str, Any]) -> dict[str, int]:
    """The scenario's timing, as the constants of `Replanning.tla`."""
    scenario = document["scenario"]
    s, period = scenario["replanning"], scenario["control"]["period_ms"] * 1_000_000
    end = round(document["guidance"]["final_time_s"] * 1e9)
    ns = {name: round(s[name] * 1e9) for name in ("every_s", "lead_s", "min_to_go_s")}
    last = math.ceil(end / period)
    return dict(
        End=last,
        Every=ns["every_s"] // period,
        Lead=ns["lead_s"] // period,
        # The last tick at which a request leaves enough time, written as time left.
        MinToGo=last - (end - ns["min_to_go_s"]) // period,
    )


def _tlc(module: str, configuration: str, extra: str = "", source: Path | None = None) -> str:
    java = _java()
    if not java or not TLC.exists():
        raise NotRun(f"TLC or Java is missing: {SETUP}")
    with tempfile.TemporaryDirectory() as folder:
        for file in (source or HOME / "tla").glob("*.tla"):
            shutil.copy(file, folder)
        if extra:
            (Path(folder) / f"{module}.tla").write_text(extra)
        (Path(folder) / f"{module}.cfg").write_text(configuration)
        # TLC unpacks its library into the temporary folder, where two copies would collide.
        command = [java, "-XX:+UseParallelGC", f"-Djava.io.tmpdir={folder}", "-cp", str(TLC)]
        command += ["tlc2.TLC", "-workers", "auto", "-metadir", f"{folder}/states", module]
        try:
            done = subprocess.run(
                command, cwd=folder, capture_output=True, text=True, timeout=TIMEOUT_S
            )
        except subprocess.TimeoutExpired:
            raise NotRun(f"TLC had not finished after {TIMEOUT_S:g} s") from None
    return done.stdout + done.stderr


def _first_error(output: str) -> str:
    return next((x for x in output.splitlines() if x.startswith("Error:")), "no answer from TLC")


def timing(document: dict[str, Any], source: Path | None = None) -> Evidence:
    """With this scenario's timing, can any order of answers break the rules?"""
    question = "Replanning: every order of answers"
    if not document["scenario"].get("replanning"):
        return Evidence(question, "not run", "this scenario does not plan again in flight")
    if document["guidance"]["reference"] is None:
        return Evidence(question, "not run", "there was no plan to fly")
    constants = " ".join(f"{k} = {v}" for k, v in _ticks(document).items())
    configuration = (
        f"SPECIFICATION Spec\nCONSTANTS {constants}\nINVARIANTS {' '.join(RULES)}\n"
        "PROPERTY Onward\nCHECK_DEADLOCK FALSE\n"
    )
    try:
        output = _tlc("Replanning", configuration, source=source)
    except NotRun as why:
        return Evidence(question, "not run", str(why))
    if "No error has been found" in output:
        found = re.findall(r"([\d,]+) distinct states found, 0 states left", output)
        return Evidence(
            question, "pass", f"{int(found[-1].replace(',', '')):,} states, all allowed"
        )
    return Evidence(question, "fail", _first_error(output))


def trace(document: dict[str, Any]) -> Evidence:
    """Did this run do only what the model allows?"""
    question = "Replanning: this run follows the model"
    events, log = document.get("replans"), document["telemetry"]
    if events is None:
        return Evidence(question, "not run", "this run did not plan again in flight")
    period_s = document["scenario"]["control"]["period_ms"] / 1000
    ticks = _ticks(document)
    starts = [round(t / period_s) for t in log["time_s"][:-1]]
    # The plan each command came from must be the last one started.
    begun = {
        round(e["time_s"] / period_s): e["plan_start_s"] for e in events if e["event"] == "started"
    }
    following, steered = 0.0, [t for t in starts if t < ticks["End"]]
    for tick, used in zip(steered, log["plan_start_s"], strict=False):
        following = begun.get(tick, following)
        if used != following:
            return Evidence(
                question, "fail", f"at {tick * period_s:g} s it flew a plan that was not in force"
            )
    recorded = ", ".join(
        f'<<{round(e["time_s"] / period_s)}, "{e["event"]}", '
        f"{round(e['plan_start_s'] / period_s)}>>"
        for e in events
    )
    module = f"---- MODULE Run ----\nEXTENDS Trace\nRecorded == <<{recorded}>>\n====\n"
    constants = " ".join(f"{k} = {v}" for k, v in ticks.items())
    configuration = (
        f"SPECIFICATION TraceSpec\nCONSTANTS {constants} Stop = {len(steered)}\n"
        "CONSTANT Events <- Recorded\nINVARIANT NotFollowed\nCHECK_DEADLOCK FALSE\n"
    )
    try:
        output = _tlc("Run", configuration, module)
    except NotRun as why:
        return Evidence(question, "not run", str(why))
    if "Invariant NotFollowed is violated" in output:
        return Evidence(question, "pass", f"{len(events)} events, all allowed")
    if "No error has been found" in output:
        return Evidence(question, "fail", "the model allows no run with these events")
    return Evidence(question, "fail", _first_error(output))


# Lean: is the plan safe at every instant?


def _plan(document: dict[str, Any]) -> dict[str, Any]:
    scenario, vehicle = document["scenario"], document["vehicle"]
    reference, engine = document["guidance"]["reference"], vehicle["engine"]
    reserve = scenario["guidance"]["thrust_reserve_fraction"]
    held = reserve * (engine["max_thrust_n"] - engine["min_thrust_n"])
    target = list(scenario["target"]["position_m"])
    if last := scenario.get("final_descent"):
        target[2] += last["height_m"]
    angle = scenario["constraints"]["glide_slope_half_angle_deg"]
    times = reference["time_s"]
    return dict(
        r=[a - b for a, b in zip(reference["position_m"][0], target, strict=True)],
        v=reference["velocity_m_s"][0],
        g=scenario["guidance"]["gravity_m_s2"],
        mass=reference["mass_kg"][0],
        thirst=1 / (engine["isp_s"] * STANDARD_GRAVITY_M_S2),
        tmin=engine["min_thrust_n"] + held,
        tmax=engine["max_thrust_n"] - held,
        dry=vehicle["dry_mass_kg"],
        slope=None if angle is None else math.tan(math.radians(angle)),
        slack=SLACK_M,
        give=THRUST_SLACK * engine["max_thrust_n"],
        legs=[
            dict(h=b - a, u=u)
            for a, b, u in zip(times, times[1:], reference["thrust_accel_start_m_s2"], strict=False)
        ],
    )


def proof(document: dict[str, Any]) -> Evidence:
    """Has a checker that is proved correct accepted this plan?"""
    question = "Plan: safe at every instant"
    if document["schema"] != "talaria.run/1":
        return Evidence(question, "not run", "the proof covers a point mass landing only")
    reference = document["guidance"]["reference"]
    if reference is None:
        return Evidence(question, "not run", "there is no plan")
    if reference["thrust_accel_start_m_s2"] != reference["thrust_accel_end_m_s2"]:
        return Evidence(question, "not run", "the proof needs steady thrust between points")
    program = HOME / "checker" / ".lake" / "build" / "bin" / "check"
    if not program.exists():
        return Evidence(question, "not run", f"the Lean checker is not built: {SETUP}")
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(_plan(document), file)
        file.flush()
        done = subprocess.run(
            [program, file.name], capture_output=True, text=True, timeout=TIMEOUT_S
        )
    if done.returncode == 0:
        limits = document["scenario"]["constraints"]
        rest = [n for n in ("max_speed_m_s", "max_tilt_deg") if limits[n] is not None]
        covered = "glide slope, thrust, dry mass and arrival"
        return Evidence(question, "pass", covered + (f"; not {' or '.join(rest)}" if rest else ""))
    return Evidence(question, "fail", (done.stdout + done.stderr).strip())
