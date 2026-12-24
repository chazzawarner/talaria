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
