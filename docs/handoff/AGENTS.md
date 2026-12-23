# Instructions for the implementation agent

- First inspect the repository, environment, dependency availability and licences. Verify upstream APIs against pinned versions; do not assume earlier discussion accurately describes current Basilisk or MuJoCo capabilities.
- Produce a short design review and ADRs before major implementation. Challenge abstractions with concrete experiments; prefer minimal vertical slices over scaffolding.
- Use Python initially for orchestration and reference mathematics; keep interfaces backend-neutral. Introduce Rust (PyO3/maturin, nalgebra, Clarabel.rs) where measured benefits or standalone deployment justify it. Do not maintain duplicate implementations without a parity test.
- Keep guidance, prediction, physical truth, navigation, control, allocation and mission execution independent. No guidance imports from simulation backends. No truth leakage into flight software except explicitly labelled ideal-navigation tests.
- Use SI units, explicit frame IDs, epochs, conventions and validity; document every state/control ordering. Fail loudly on incompatible connections, unsupported physics and infeasible optimisation.
- Run tests and report actual results, commands, solver versions, tolerances and limitations. Never invent benchmark numbers. Use fixed seeds and capture manifests.
- Do not fork Basilisk until a demonstrated need. Do not build a general plugin marketplace, distributed bus or graphical editor before the core works.
- Work incrementally: propose a plan, implement POC, review evidence, then MVP. Keep a running decision log and list unresolved questions. Use public/synthetic spacecraft data only.

## Initial commands (proposed, not existing)
`uv sync` / `uv run pytest` / `uv run spacecraft-lab run scenarios/mars_descent.yaml` / `uv run spacecraft-lab validate scenarios/mars_descent.yaml`
