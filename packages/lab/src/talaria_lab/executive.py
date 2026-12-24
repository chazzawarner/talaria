"""Decides which plan is flown while new ones are being worked out.

The rules are `formal/tla/Replanning.tla`, checked for every order in which answers can arrive.
Change one and revisit the other. The method names are the steps of that model.

If a new plan is late, refused or never comes, the lander keeps flying the one it has. That one was
checked and stays valid until its own end, so there is always something safe to fly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from talaria_contracts import NS_PER_S, NavigationState, Trajectory

from .config import Replanning

# Works out a plan from a predicted state. Returns it with the reason there is none, if so.
Planner = Callable[[NavigationState, float], tuple[Trajectory | None, str]]


@dataclass
class Request:
    start_ns: int
    answer_ns: int
    plan: Trajectory | None
    reason: str


@dataclass
class Executive:
    active: Trajectory
    settings: Replanning
    planner: Planner
    end_ns: int
    events: list[dict[str, Any]] = field(default_factory=list)
    pending: Request | None = None
    queued: Trajectory | None = None
    next_ns: int = field(init=False)

    def __post_init__(self) -> None:
        self.next_ns = self.active.epoch_ns + round(self.settings.every_s * NS_PER_S)

    def _did(self, now: int, what: str, start: int, reason: str = "") -> None:
        self.events.append(
            dict(time_s=now / NS_PER_S, event=what, plan_start_s=start / NS_PER_S, reason=reason)
        )

    def tick(self, nav: NavigationState) -> Trajectory:
        """The plan to follow from now until the next tick."""
        now = nav.time_ns
        self.answer(now)
        self.swap(now)
        self.ask(nav)
        return self.active

    def answer(self, now: int) -> None:
        ask = self.pending
        if not ask or now < ask.answer_ns:
            return
        self.pending = None
        if ask.plan is None:
            self._did(now, "refused", ask.start_ns, ask.reason)
        elif not (ask.plan.epoch_ns == ask.start_ns >= now):
            self._did(now, "refused", ask.start_ns, "it does not start when it was asked to")
        elif abs(ask.plan.epoch_ns + ask.plan.duration_s * NS_PER_S - self.end_ns) > 1000:
            self._did(now, "refused", ask.start_ns, "it does not end when it was asked to")
        else:
            self.queued = ask.plan
            self._did(now, "accepted", ask.start_ns)

    def swap(self, now: int) -> None:
        if self.queued and self.queued.epoch_ns <= now:
            self.active, self.queued = self.queued, None
            self._did(now, "started", self.active.epoch_ns)
        elif self.pending and self.pending.start_ns <= now:
            self._did(now, "late", self.pending.start_ns, "no answer in time")
            self.pending = None

    def ask(self, nav: NavigationState) -> None:
        now, s = nav.time_ns, self.settings
        start = now + round(s.lead_s * NS_PER_S)
        left_ns = self.end_ns - start
        if now < self.next_ns or self.pending or self.queued:
            return
        if left_ns < round(s.min_to_go_s * NS_PER_S):
            return
        plan, reason = self.planner(self._predict(nav, start), left_ns / NS_PER_S)
        self.pending = Request(start, now + round(s.solve_s * NS_PER_S), plan, reason)
        self.next_ns = now + round(s.every_s * NS_PER_S)
        self._did(now, "asked", start)

    def _predict(self, nav: NavigationState, start_ns: int) -> NavigationState:
        """Where the lander will be if it goes on as planned, carrying the error it has now."""
        plan = self.active
        r0, v0, m0, _ = plan.sample((nav.time_ns - plan.epoch_ns) / NS_PER_S)
        r1, v1, m1, _ = plan.sample((start_ns - plan.epoch_ns) / NS_PER_S)
        ahead = (start_ns - nav.time_ns) / NS_PER_S
        off, drift = nav.position_m - r0, nav.velocity_m_s - v0
        return replace(
            nav,
            time_ns=start_ns,
            position_m=r1 + off + drift * ahead,
            velocity_m_s=v1 + drift,
            mass_kg=nav.mass_kg * m1 / m0,
        )
