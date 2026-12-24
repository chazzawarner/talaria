"""Takes new plans from guidance in flight, and decides whether each may be flown.

When to plan again, and from where, is guidance's own business (`InFlightGuidance`). Talaria asks
once a control period whether it has a new plan, checks any it gives as strictly as the first, and
goes on with the old one until the new one starts. A plan that is refused changes nothing.

The rules are `formal/tla/Replanning.tla`. Change one and revisit the other. The method names are
the steps of that model.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from talaria_contracts import (
    NS_PER_S,
    InFlightGuidance,
    NavigationState,
    PoweredDescentProblem,
    Trajectory,
)


@dataclass
class Executive:
    active: Trajectory
    guidance: InFlightGuidance
    # The problem as it now stands: from this state, with this long to go.
    pose: Callable[[NavigationState, float], PoweredDescentProblem]
    refusal: Callable[[Trajectory], str]  # why a plan breaks the problem's limits, or nothing
    queued: Trajectory | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    plans: list[Trajectory] = field(default_factory=list)  # every one accepted, in order

    @property
    def end_ns(self) -> int:
        return self.active.end_ns

    def _did(self, now: int, what: str, **more: Any) -> None:
        self.events.append(dict(time_s=now / NS_PER_S, event=what, **more))

    def tick(self, nav: NavigationState) -> Trajectory:
        """The plan to follow from now until the next tick."""
        self.offer(nav)
        self.swap(nav.time_ns)
        return self.active

    def offer(self, nav: NavigationState) -> None:
        """Nothing guidance does here may stop the flight: at worst there is no new plan."""
        now, began = nav.time_ns, time.perf_counter()
        try:
            posed = self.pose(nav, (self.end_ns - now) / NS_PER_S)
            answer = self.guidance.update(posed, self.active)
            if answer is None:
                return
            plan = answer.trajectory
            why = f"{answer.status}: {answer.diagnostics.message}".strip(": ")
        except Exception as error:
            plan, why = None, f"{type(error).__name__}: {error}"
        took = dict(took_s=time.perf_counter() - began)
        if plan is None:
            return self._did(now, "no_plan", reason=why, **took)
        about = dict(plan_start_s=plan.epoch_ns / NS_PER_S, plan_end_s=plan.end_ns / NS_PER_S)
        if reason := self._unfit(now, plan):
            return self._did(now, "refused", reason=reason, **about, **took)
        self.queued = plan
        self.plans.append(plan)
        self._did(now, "accepted", **about, **took)

    def _unfit(self, now: int, plan: Trajectory) -> str:
        if plan.epoch_ns < now:
            return "it starts in the past"
        if plan.epoch_ns >= self.end_ns:
            return "it starts after the plan being flown has ended"
        try:
            return self.refusal(plan)
        except Exception as error:
            return f"{type(error).__name__}: {error}"

    def swap(self, now: int) -> None:
        if self.queued and self.queued.epoch_ns <= now:
            self.active, self.queued = self.queued, None
            self._did(
                now,
                "started",
                plan_start_s=self.active.epoch_ns / NS_PER_S,
                plan_end_s=self.end_ns / NS_PER_S,
            )
