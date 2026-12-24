from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .experiment import Run

PLAN, TRUTH, LIMIT = "#8a8f98", "#1f6feb", "#c2410c"


def grid(fig: Any, axes: Any) -> None:
    for ax in axes.flat:
        ax.grid(alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        if not ax.get_xlabel():
            ax.set_xlabel("time (s)")


def save_plots(run: Run, path: Path) -> None:
    ref = run.solution.trajectory
    if ref is None or not run.telemetry:
        return  # nothing was flown
    log = {k: np.array(v) for k, v in run.telemetry.items()}
    t, r, v, m = log["time_s"], log["position_m"], log["velocity_m_s"], log["mass_kg"]
    target, engine = run.problem.target_position_m, run.vehicle.engine
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{run.scenario.name} | {run.scenario.guidance.algorithm} | {run.outcome}")

    ax = axes[0, 0]
    ground = np.linalg.norm(r[:, :2] - target[:2], axis=1)
    height = r[:, 2] - target[2]
    ref_ground = np.linalg.norm(ref.position_m[:, :2] - target[:2], axis=1)
    ax.plot(ref_ground, ref.position_m[:, 2] - target[2], color=PLAN, lw=4, alpha=0.5, label="plan")
    ax.plot(ground, height, color=TRUTH, label="truth")
    half_angle = run.problem.constraints.glide_slope_half_angle_deg
    if half_angle is not None:
        x = np.array([0, max(ground.max(), 1.0) * 1.1])
        ax.plot(x, x / np.tan(np.radians(half_angle)), "--", color=LIMIT, label="glide slope")
    ax.set(title="Descent profile", xlabel="ground range to target (m)", ylabel="height (m)")
    ax.legend()

    ax = axes[0, 1]
    for i, (name, style) in enumerate(zip(("east", "north", "up"), ("-", "--", ":"), strict=True)):
        ax.plot(t, v[:, i], style, color=TRUTH, label=name)
    ax.set(title="Velocity (truth)", xlabel="time (s)", ylabel="m/s")
    ax.legend()

    ax = axes[0, 2]
    ax.plot(
        t[:-1],
        np.linalg.norm(log["applied_force_n"][:-1], axis=1) / 1e3,
        color=TRUTH,
        label="applied",
    )
    ax.axhline(engine.max_thrust_n / 1e3, ls="--", color=LIMIT, label="engine limits")
    ax.axhline(engine.min_thrust_n / 1e3, ls="--", color=LIMIT)
    ax.set(title="Thrust magnitude", xlabel="time (s)", ylabel="kN")
    ax.legend()

    ax = axes[1, 0]
    ax.plot(t, m, color=TRUTH, label="truth")
    ax.axhline(run.vehicle.dry_mass_kg, ls="--", color=LIMIT, label="dry mass")
    ax.set(title="Mass", xlabel="time (s)", ylabel="kg")
    ax.legend()

    ax = axes[1, 1]
    ax.semilogy(
        t, np.maximum(np.linalg.norm(r - log["reference_position_m"], axis=1), 1e-12), color=TRUTH
    )
    ax.set(title="Tracking error", xlabel="time (s)", ylabel="position error (m)")

    ax = axes[1, 2]
    if half_angle is not None:
        ax.plot(t, height * np.tan(np.radians(half_angle)) - ground, color=TRUTH)
        ax.axhline(0, ls="--", color=LIMIT)
    ax.set(title="Glide slope margin (truth)", xlabel="time (s)", ylabel="horizontal margin (m)")
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _zone(ax: Any, d: dict[str, Any]) -> None:
    from matplotlib.patches import Ellipse

    for passed, colour, mark, name in ((True, TRUTH, "o", "passed"), (False, LIMIT, "x", "failed")):
        points = np.array(
            [r["landing"] for r in d["runs"] if r["landing"] and r["passed"] is passed]
        )
        if len(points):
            ax.scatter(*points.T, s=16, color=colour, marker=mark, alpha=0.6, label=name, lw=1)
    zone = d["summary"]["landing_zone"]
    for e in zone["ellipses"] if zone else []:
        a, b = e["semi_axes_m"]
        shape = Ellipse(
            zone["centre_m"], 2 * a, 2 * b, angle=e["angle_deg"], fill=False, color=PLAN
        )
        ax.add_patch(shape)
        turn = np.radians(e["angle_deg"])
        top = zone["centre_m"][1] + np.hypot(a * np.sin(turn), b * np.cos(turn))
        ax.annotate(f"{e['chance']:.0%}", (zone["centre_m"][0], top), ha="center", va="bottom")
    ax.plot(0, 0, "+", color="black", ms=12, label="target")
    ax.set(title="Where it lands, and where the next should", xlabel="east (m)", ylabel="north (m)")
    ax.set_aspect("equal", "datalim")
    ax.legend()


def _band(ax: Any, d: dict[str, Any], name: str) -> None:
    t, q = d["bands"]["time_s"], np.array(d["bands"]["signals"][name])
    ax.fill_between(t, q[0], q[4], color=TRUTH, alpha=0.18, lw=0, label="5% to 95% of runs")
    ax.fill_between(t, q[1], q[3], color=TRUTH, alpha=0.3, lw=0, label="25% to 75%")
    ax.plot(t, q[2], color=TRUTH, label="median")
    ax.set(title=name)


def _spread(ax: Any, d: dict[str, Any], name: str) -> None:
    values = [r["results"][name] for r in d["runs"] if name in r["results"]]
    ax.hist(values, bins="auto", color=TRUTH, alpha=0.45)
    top = ax.get_ylim()[1]
    for i, (q, x) in enumerate(d["summary"]["results"][name]["quantiles"].items()):
        height = top * (1.05 + 0.06 * i)
        low, high = (x[k] if x[k] is not None else np.nan for k in ("low", "high"))
        ax.plot([low, high], [height, height], color="black", lw=1.5)
        ax.plot(x["value"], height, "o", color="black", ms=5)
        ax.annotate(f" {float(q):.0%}", (np.nanmax([high, x["value"]]), height), va="center")
    ax.set(title=name, xlabel="value, with 95% intervals on each quantile", ylabel="runs")


def save_campaign_plots(d: dict[str, Any], path: Path) -> None:
    """Landing zones if there is ground, then the headline numbers, then the first few signals."""
    names = list(d["summary"]["results"])[:5]
    known = list(d["bands"].get("signals", {}))
    wanted = [n for n in ("position_m.2", "velocity_m_s.2", "mass_kg") if n in known] or known[:3]
    panels: list[tuple[Any, ...]] = [(_zone,)] if d["summary"]["landing_zone"] else []
    panels += [(_spread, n) for n in names] + [(_band, n) for n in wanted]
    if not panels:
        return
    rows = -(-len(panels) // 3)
    fig, axes = plt.subplots(rows, 3, figsize=(15, 4.3 * rows), layout="constrained", squeeze=False)
    rate = d["summary"]["pass_rate"]
    fig.suptitle(
        f"{d['campaign']['name']}: {d['summary']['passed']} of {d['summary']['runs']} passed "
        f"({rate['value']:.1%}, 95% interval {rate['low']:.1%} to {rate['high']:.1%})"
    )
    for ax, (draw, *rest) in zip(axes.flat, panels, strict=False):
        draw(ax, d, *rest)
    for ax in axes.flat[len(panels) :]:
        ax.set_axis_off()
    axes.flat[len(names) + (panels[0][0] is _zone)].legend() if wanted else None
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)
