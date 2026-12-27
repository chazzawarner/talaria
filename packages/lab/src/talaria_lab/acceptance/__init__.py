"""Whether an installed plugin keeps to the interface, before anyone relies on it.

    from talaria_lab.acceptance import accept

    assert accept("least_effort", {"segments": 60}).verdict == "accepted"

It poses a few small made-up problems, twice, in two separate processes, and judges the answers with
the checks every run uses. Nothing is flown. "Accepted" means the plugin can be plugged in and
believed about its own answers: not that they are the best ones, nor that a craft would fly them.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from importlib.metadata import EntryPoint, entry_points, version
from pathlib import Path
from typing import Any, Literal

import numpy as np
from talaria_contracts import (
    AttitudeDescentProblem,
    GuidanceSolution,
    GuidanceStatus,
    ImpulsePlan,
    InfeasibilityProof,
    NavigationState,
    PoweredDescentProblem,
    RigidTrajectory,
    SolverDiagnostics,
    Trajectory,
)

from ..executive import Executive
from ..experiment import planning_checks
from ..problems import attitude_landing, rendezvous
from ..verification import (
    LENGTH_TOL_M,
    MASS_TOL_KG,
    SPEED_TOL_M_S,
    Check,
    infeasibility_checks,
)
from . import child
from .child import AGAIN, ELSEWHERE, IMPOSSIBLE, IN_FLIGHT, KINDS, ORDINARY, digest

SCHEMA = "talaria.acceptance/1"
LIMIT_S = 60.0  # for each thing the plugin is asked to do
TIME_TOL_S = 1e-6
PLANTED_FOLDER = Path(__file__).parent / "planted"

INTERFACE = "Loads and fits the interface"
APART = "Keeps apart from the lab and simulators"
SETTINGS = "Refuses a setting it does not know"
ANSWERS = "Answers every problem"
UNCHANGED = "Leaves the problem as it was"
LIMITS = "Plans keep every limit and arrive"
ENDS = "Plans start and end where asked"
HONEST = "Says so when it has no plan"
PROOF = "Proof that there is no plan"
AGAIN_SAME = "Same answer when asked again"
ELSEWHERE_SAME = "Same answer in another process"
FLIGHT = "New plans in flight"
RIGHT = "The answer is the right one"


@dataclass(frozen=True)
class Finding:
    """`blocked` should have been looked into and could not be. `not run` does not apply."""

    question: str
    status: Literal["pass", "warn", "fail", "blocked", "not run"]
    detail: str


@dataclass(frozen=True)
class Acceptance:
    plugin: dict[str, Any]
    config: dict[str, Any]
    findings: list[Finding]
    answers_sha256: str | None  # of every answer in full, less what solvers say of themselves

    @property
    def verdict(self) -> Literal["accepted", "rejected", "unverified"]:
        said = {f.status for f in self.findings}
        if "fail" in said:
            return "rejected"
        return "unverified" if "blocked" in said else "accepted"

    @property
    def document(self) -> dict[str, Any]:
        """The same each time on the same machine, so it says nothing of when or how long."""
        packages = ("talaria-contracts", "talaria-lab", "numpy", "scipy")
        return dict(
            schema=SCHEMA,
            plugin=self.plugin,
            config=self.config,
            verdict=self.verdict,
            findings=[vars(f) for f in self.findings],
            answers_sha256=self.answers_sha256,
            judged_by=dict(
                lab_sha256=digest(Path(__file__).parents[1]),
                python=platform.python_version(),
                platform=platform.platform(),
                packages={p: version(p) for p in packages},
            ),
        )


# Running it


def _run(request: dict[str, Any], hash_seed: int) -> dict[str, dict[str, Any]]:
    """What each step noted. A step the process did not live through has only an `error`."""
    with tempfile.TemporaryDirectory(prefix="talaria-accept-") as folder:
        asked, notes, said = (Path(folder) / n for n in ("request.json", "notes", "stderr"))
        asked.write_text(json.dumps(request))
        command = [sys.executable, "-P", str(Path(child.__file__)), str(asked), str(notes)]
        with said.open("w") as errors:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=errors,
                env=os.environ | {"PYTHONHASHSEED": str(hash_seed)},
                start_new_session=True,
            )
            try:
                # Each step has its own limit. This one is for a plugin that takes that alarm away.
                code: int | None = process.wait(request["limit_s"] * (len(request["ask"]) + 2) + 30)
            except subprocess.TimeoutExpired:
                code = None
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)  # with anything it started
                except (ProcessLookupError, PermissionError):
                    pass  # nothing is left
                process.wait()
        done, began = {}, "start"
        for line in notes.read_text().splitlines() if notes.exists() else []:
            note = json.loads(line)
            if "began" in note:
                began = note["began"]
            else:
                done[note.pop("step")] = note
        if began != "end" and not done.get(began, {}).get("error"):
            if code is None or code == -signal.SIGALRM:
                why = f"no answer in {request['limit_s']:g} s"
            else:
                last = [x for x in said.read_text(errors="replace").splitlines() if x.strip()][-1:]
                why = ": ".join([f"it ended the process, with code {code}", *last])
            done[began] = dict(error=why, brought=[], lost=True)
        return done


# Judging it


@dataclass(frozen=True)
class Judge:
    """What the parent needs to know of a kind of guidance, beside what `child.Kind` holds."""

    plan: str  # the field of the solution that holds it
    read: Callable[..., Any]
    limits: Callable[[Any, Any], list[Check]]
    ends: Callable[[Any, Any], list[Check]] | None


def _apart(a: Any, b: Any) -> float:
    return float(np.linalg.norm(np.asarray(a) - np.asarray(b)))


def _landing_ends(p: PoweredDescentProblem, plan: Trajectory) -> list[Check]:
    start = p.initial
    return [
        Check("starts at another time", abs(plan.epoch_ns - start.time_ns) / 1e9, 0.0, "s"),
        Check("takes another time", abs(plan.duration_s - p.final_time_s), TIME_TOL_S, "s"),
        Check("starts elsewhere", _apart(plan.position_m[0], start.position_m), LENGTH_TOL_M, "m"),
        Check(
            "starts at another speed", _apart(plan.velocity_m_s[0], start.velocity_m_s),
            SPEED_TOL_M_S, "m/s",
        ),
        Check("starts with another mass", abs(plan.mass_kg[0] - start.mass_kg), MASS_TOL_KG, "kg"),
        Check(
            "uses another gravity", _apart(plan.gravity_m_s2, p.prediction.gravity_m_s2),
            1e-9, "m/s^2",
        ),
    ]  # fmt: skip


def _attitude_ends(p: AttitudeDescentProblem, plan: RigidTrajectory) -> list[Check]:
    start = p.initial
    way, speed = (_apart(a, b) for a, b in (
        (start.position_m, p.target_position_m), (start.velocity_m_s, p.target_velocity_m_s)
    ))  # fmt: skip
    near, slow = (
        attitude_landing.PLAN_POSITION_TOL * way,
        attitude_landing.PLAN_SPEED_TOL * max(speed, 1.0),
    )
    q = plan.quaternion[0]  # and -q is the same attitude
    turned = min(_apart(q, start.quaternion), _apart(-q, start.quaternion))
    checks = [
        Check("starts elsewhere", _apart(plan.position_m[0], start.position_m), near, "m"),
        Check("starts at another speed", _apart(plan.velocity_m_s[0], start.velocity_m_s), slow,
              "m/s"),
        Check("starts with another mass", abs(plan.mass_kg[0] - start.mass_kg), MASS_TOL_KG, "kg"),
    ]  # fmt: skip
    if not p.attitude_free:
        checks.append(Check("starts at another attitude", turned, 1e-4, ""))
    return checks


JUDGES: dict[str, Judge] = {
    "talaria.guidance": Judge("trajectory", Trajectory, planning_checks, _landing_ends),
    "talaria.attitude_guidance": Judge(
        "trajectory", RigidTrajectory, attitude_landing.plan_checks, _attitude_ends
    ),
    "talaria.impulsive_guidance": Judge("plan", ImpulsePlan, rendezvous.plan_checks, None),
}


def _read(group: str, answer: dict[str, Any]) -> Any:
    """The answer made again by the contracts' own constructors, which refuse a malformed one."""
    judge, parts = JUDGES[group], dict(answer)
    parts["status"] = GuidanceStatus(parts["status"])
    parts["diagnostics"] = SolverDiagnostics(**parts["diagnostics"])
    if parts[judge.plan]:
        parts[judge.plan] = judge.read(**parts[judge.plan])
    if proof := parts.get("proof"):
        arrays = {k: np.array(proof[k], float) for k in ("rows", "columns", "values", "b", "z")}
        cones = tuple((str(kind), int(size)) for kind, size in proof["cones"])
        parts["proof"] = InfeasibilityProof(cones=cones, **arrays)
    return KINDS[group].solution(**parts)


def _worst(check: Callable[[Any, Any], list[Check]], problem: Any, plan: Any) -> str:
    """The first check a plan fails, or nothing."""
    try:
        failed = next((c for c in check(problem, plan) if not c.passed), None)
    except Exception as error:  # a plan so odd that it cannot be judged is not a good one
        return f"cannot be checked: {type(error).__name__}: {error}"
    if failed is None:
        return ""
    return f"{failed.name} ({failed.value:.3g} {failed.unit}, limit {failed.limit:.3g})"


def _substance(note: dict[str, Any]) -> dict[str, Any]:
    """An answer without what may differ honestly, such as how long it took."""
    return {k: v for k, v in (note.get("answer") or {}).items() if k != "diagnostics"}


def _in_flight(note: dict[str, Any], problem: Any, first: Any) -> Finding:
    """Offers go through the part of Talaria that takes them in a real flight."""
    if note.get("error"):
        return Finding(FLIGHT, "fail", note["error"])
    if note["asked"] is None or first is None:
        return Finding(FLIGHT, "blocked", "it made no first plan to change")
    if not note["asked"]:
        return Finding(FLIGHT, "not run", "it has no `update`")
    offers = note["offers"]
    if not offers:
        return Finding(FLIGHT, "not run", f"it offered none in {note['asked']} asks, set up so")
    said: dict[str, Any] = {}

    class Said:
        def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
            raise AssertionError("only `update` is asked")

        def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution:
            answer: GuidanceSolution = _read("talaria.guidance", said["answer"])
            return answer

    def pose(nav: NavigationState, left_s: float) -> PoweredDescentProblem:
        return replace(problem, initial=nav, final_time_s=left_s)  # type: ignore[no-any-return]

    def refusal(plan: Trajectory) -> str:
        r, v, m, _ = plan.sample(0)
        return _worst(planning_checks, pose(NavigationState(plan.epoch_ns, r, v, m),
                                            plan.duration_s), plan)  # fmt: skip

    executive = Executive(first, Said(), pose, refusal)
    for offer in offers:
        at = f"at {(offer['time_ns'] - first.epoch_ns) / 1e9:.3g} s"
        if offer["error"] or offer["changed"]:
            why = offer["error"] or "it changed the problem it was given"
            return Finding(FLIGHT, "fail", f"{at}: {why}")
        said = offer
        r, v, m, _ = first.sample((offer["time_ns"] - first.epoch_ns) / 1e9)
        executive.offer(NavigationState(offer["time_ns"], r, v, m))
        event = executive.events[-1]
        if event["event"] == "refused":
            return Finding(FLIGHT, "fail", f"{at} Talaria refuses its plan: {event['reason']}")
        if event["event"] == "no_plan" and not offer["answer"]["diagnostics"]["message"]:
            return Finding(FLIGHT, "fail", f"{at}: {event['reason']}, and it does not say why")
    taken = len(executive.plans)
    return Finding(
        FLIGHT, "pass" if taken else "blocked", f"{taken} of {len(offers)} offered were good plans"
    )


def _examine(
    entry: str, group: str, config: dict[str, Any], path: Sequence[str], limit_s: float
) -> tuple[list[Finding], dict[str, Any]]:
    """What was found, and the notes of the first process."""
    cases, judge = KINDS[group].cases(), JUDGES[group]
    request = dict(entry=entry, group=group, config=config, path=list(path), limit_s=limit_s)
    order = [*cases, AGAIN, *([IN_FLIGHT] if group == "talaria.guidance" else [])]
    notes = _run(request | {"ask": order}, hash_seed=1)
    found: list[Finding] = []

    def say(question: str, status: Any, detail: str) -> None:
        found.append(Finding(question, status, detail))

    load = notes.get("load") or notes["start"]
    if load["error"]:
        say(INTERFACE, "fail", load["error"])
        rest = (APART, SETTINGS, ANSWERS, UNCHANGED, LIMITS, ENDS, HONEST, PROOF, AGAIN_SAME,
                ELSEWHERE_SAME, FLIGHT)  # fmt: skip
        for question in rest:
            say(question, "blocked", "it did not load")
        say(RIGHT, "not run", "it did not load")
        return found, notes
    say(INTERFACE, "pass", KINDS[group].protocol.__name__)

    asked = [n for n in order if n != IN_FLIGHT]
    lost = next((f"{k}: {n['error']}" for k, n in notes.items() if n.get("lost")), "")

    if brought := sorted({m for n in notes.values() for m in n["brought"]}):
        say(APART, "fail", f"it imports {', '.join(brought)}, where it could see the truth")
    elif lost:
        say(APART, "blocked", f"not seen to the end: {lost}")
    else:
        say(APART, "pass", "nothing of theirs was imported, up to its last answer")

    if "refused" not in notes.get("settings", {}):
        say(SETTINGS, "fail", lost)
    elif notes["settings"]["refused"]:
        say(SETTINGS, "pass", f"{child.UNKNOWN_SETTING!r} was refused")
    else:
        say(SETTINGS, "fail", "a misspelt setting would be ignored")

    answers: dict[str, Any] = {}
    faults = []
    for name in asked:
        note = notes.get(name)
        if note is None:
            continue  # the process was lost before it, which is said of the one that lost it
        if note["error"]:
            faults.append(f"{name}: {note['error']}")
            continue
        try:
            answers[name] = _read(group, note["answer"])
        except (ValueError, TypeError) as error:
            faults.append(f"{name}: {error}")
    if faults or lost:
        say(ANSWERS, "fail", faults[0] if faults else lost)
    else:
        say(ANSWERS, "pass", f"{len(asked)} of {len(asked)}")

    changed = [n for n in asked if notes.get(n, {}).get("changed")]
    if changed:
        say(UNCHANGED, "fail", ", ".join(changed))
    elif len(answers) < len(asked):
        say(UNCHANGED, "blocked", f"only {len(answers)} of {len(asked)} were answered")
    else:
        say(UNCHANGED, "pass", "")

    solvable = [n for n in (ORDINARY, ELSEWHERE) if n in cases]
    plans = {n: getattr(answers[n], judge.plan) for n in solvable if n in answers}
    missing = []
    for name in solvable:
        if name not in answers:
            missing.append(f"{name}: it gave no answer")
        elif plans[name] is None:
            why = answers[name].diagnostics.message
            missing.append(f"{name}: it gave no plan: {answers[name].status}: {why}")
    for question, check in ((LIMITS, judge.limits), (ENDS, judge.ends)):
        if check is None:
            say(question, "not run", "burns have no other start or end than the problem's")
            continue
        broken = [f"{n}: {w}" for n, p in plans.items() if p and (w := _worst(check, cases[n], p))]
        if broken:
            say(question, "fail", broken[0])
        elif missing:
            say(question, "blocked", missing[0])
        else:
            say(question, "pass", f"{len(solvable)} of {len(solvable)} plans")

    _say_honest(say, answers, cases, judge)
    proofs = {n: a.proof for n, a in answers.items() if getattr(a, "proof", None)}
    if not proofs:
        say(PROOF, "not run", "it offered none" if answers else "it gave no answer")
    elif bad := [
        f"{n}: {w}"
        for n, p in proofs.items()
        if (w := _worst(lambda _, proof: infeasibility_checks(proof), None, p))
    ]:
        say(PROOF, "fail", bad[0])
    else:
        say(PROOF, "pass", "checked by arithmetic, without solving")

    both = [_substance(notes.get(n, {})) for n in (ORDINARY, AGAIN)]
    if not all(both):
        say(AGAIN_SAME, "blocked", "it did not answer twice")
    elif both[0] == both[1]:
        say(AGAIN_SAME, "pass", "bit for bit, with other problems in between")
    else:
        say(AGAIN_SAME, "fail", "it differs after other problems: something is remembered")

    if len(answers) < len(asked):
        say(ELSEWHERE_SAME, "blocked", "the first process did not answer everything")
    else:
        second = _run(request | {"ask": [*cases][::-1]}, hash_seed=2)
        differ = [n for n in cases if _substance(second.get(n, {})) != _substance(notes[n])]
        if differ:
            why = second.get(differ[0], {}).get("error") or "the answer differs"
            say(ELSEWHERE_SAME, "fail", f"{differ[0]}: {why}")
        else:
            say(ELSEWHERE_SAME, "pass", "bit for bit, asked in another order")

    if IN_FLIGHT not in order:
        say(FLIGHT, "not run", "this kind plans once")
    elif IN_FLIGHT not in notes:
        say(FLIGHT, "blocked", lost)
    else:
        found.append(_in_flight(notes[IN_FLIGHT], cases[ORDINARY], plans.get(ORDINARY)))
    say(RIGHT, "not run", "compare it with a published case or a solver you did not write")
    return found, notes


def _say_honest(
    say: Callable[[str, Any, str], None], answers: dict[str, Any], cases: Any, judge: Judge
) -> None:
    """Every problem but one has an answer, by construction, and that one has none."""
    for name, answer in answers.items():
        if name != IMPOSSIBLE and answer.status is GuidanceStatus.INFEASIBLE:
            return say(HONEST, "fail", f"{name}: it says infeasible, and there is an answer")
        if answer.status is not GuidanceStatus.SOLVED and not answer.diagnostics.message:
            return say(HONEST, "fail", f"{name}: {answer.status}, and it does not say why")
    if IMPOSSIBLE not in cases:
        return say(HONEST, "not run", "a problem of this kind always has an answer")
    if IMPOSSIBLE not in answers:
        return say(HONEST, "blocked", f"{IMPOSSIBLE}: it gave no answer")
    answer = answers[IMPOSSIBLE]
    if answer.status is not GuidanceStatus.SOLVED:
        return say(HONEST, "pass", f"{IMPOSSIBLE}: {answer.status}: {answer.diagnostics.message}")
    if why := _worst(judge.limits, cases[IMPOSSIBLE], getattr(answer, judge.plan)):
        # Allowed: an algorithm need not check itself, because Talaria does.
        return say(HONEST, "warn", f"{IMPOSSIBLE}: it says solved, and Talaria refuses it: {why}")
    say(HONEST, "fail", f"{IMPOSSIBLE}: its plan passed our checks, which are therefore wrong")


def _find(name: str) -> EntryPoint:
    """`name`, or `group:name` where two kinds of guidance share one."""
    group, _, short = name.rpartition(":")
    found = [e for g in KINDS if group in ("", g) for e in entry_points(group=g) if e.name == short]
    if len(found) == 1:
        return found[0]
    listed = ", ".join(sorted(f"{e.group}:{e.name}" for g in KINDS for e in entry_points(group=g)))
    what = "is not installed" if not found else f"is installed {len(found)} times"
    raise ValueError(f"plugin {name!r} {what}; there are {listed}")


def accept(
    name: str, config: dict[str, Any] | None = None, *, limit_s: float = LIMIT_S
) -> Acceptance:
    """Examines an installed plugin, set up with `config` as a scenario would."""
    entry, config = _find(name), config or {}
    path = [p or os.getcwd() for p in sys.path]
    findings, notes = _examine(entry.value, entry.group, config, path, limit_s)
    answers = {k: s for k, n in notes.items() if (s := _substance(n))}
    text = json.dumps(answers, sort_keys=True)
    about = dict(
        name=entry.name,
        group=entry.group,
        entry=entry.value,
        distribution=entry.dist and entry.dist.name,
        version=entry.dist and entry.dist.version,
        sha256=notes.get("load", {}).get("sha256"),
    )
    whole = hashlib.sha256(text.encode()).hexdigest() if answers else None
    return Acceptance(about, config, findings, whole)


# Whether faults are caught


@dataclass(frozen=True)
class Planted:
    name: str  # of a class in `talaria_planted`
    question: str = ""  # the one that must catch it; none if there is nothing to catch
    status: str = ""
    words: str = ""  # that must be in the detail, so that it is caught for the right reason
    found: list[Finding] = field(default_factory=list)

    @property
    def caught(self) -> bool:
        if not self.question:
            return bool(self.found) and all(f.status in ("pass", "not run") for f in self.found)
        return any(
            f.question == self.question and f.status == self.status and self.words in f.detail
            for f in self.found
        )


PLANTED = (
    Planted("Sound"),
    Planted("SoundInFlight"),
    Planted("NotThere", INTERFACE, "fail", "AttributeError"),
    Planted("NoSolve", INTERFACE, "fail", "GuidanceAlgorithm"),
    Planted("FailsToStart", INTERFACE, "fail", "no licence"),
    Planted("SeesTheSimulator", APART, "fail", "talaria_basilisk"),
    Planted("TakesAnySetting", SETTINGS, "fail", "ignored"),
    Planted("Crashes", ANSWERS, "fail", "RuntimeError"),
    Planted("Quits", ANSWERS, "fail", "ended the process"),
    Planted("Hangs", ANSWERS, "fail", "no answer in"),
    Planted("ReturnsAnotherType", ANSWERS, "fail", "returned Trajectory"),
    Planted("ChangesTheProblem", UNCHANGED, "fail", ORDINARY),
    Planted("Misses", LIMITS, "fail", "propagated"),
    Planted("TooMuchThrust", LIMITS, "fail", "thrust above maximum"),
    Planted("StartsAtZero", ENDS, "fail", "starts at another time"),
    Planted("ArrivesLate", ENDS, "fail", "takes another time"),
    Planted("FalselyInfeasible", HONEST, "fail", "there is an answer"),
    Planted("GivesNoReason", HONEST, "fail", "does not say why"),
    Planted("AlwaysGivesUp", LIMITS, "blocked", "not today"),
    Planted("Overclaims", HONEST, "warn", "Talaria refuses it"),
    Planted("FalseProof", PROOF, "fail", "room left"),
    Planted("Remembers", AGAIN_SAME, "fail", "remembered"),
    Planted("DependsOnTheProcess", ELSEWHERE_SAME, "fail", "differs"),
    Planted("CrashesInFlight", FLIGHT, "fail", "RuntimeError"),
    Planted("PlansInThePast", FLIGHT, "fail", "starts in the past"),
)


def check_the_checks(planted: Sequence[Planted] = PLANTED) -> list[Planted]:
    """Each planted plugin, examined as any other would be."""
    path = [str(PLANTED_FOLDER), *(p or os.getcwd() for p in sys.path)]

    def one(p: Planted) -> Planted:
        limit_s = 2.0 if p.name == "Hangs" else LIMIT_S
        entry = f"talaria_planted:{p.name}"
        return replace(p, found=_examine(entry, "talaria.guidance", {}, path, limit_s)[0])

    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        return list(pool.map(one, planted))
