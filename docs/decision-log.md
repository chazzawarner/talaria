# Decision log

Records: [1 Python first](adr/0001-python-first.md) · [2 Contracts](adr/0002-contracts.md) ·
[3 Analytic truth first](adr/0003-analytic-truth-first.md) ·
[4 Bracketed convexification](adr/0004-bracketed-convexification.md) ·
[5 Verification](adr/0005-verification.md) · [6 Bevy viewer](adr/0006-bevy-viewer.md) ·
[7 Entry points](adr/0007-entry-points.md)

Smaller decisions, all 2026-12-23:

| Decision | Reason |
|---|---|
| Command is `talaria`, not `spacecraft-lab` | Matches the repository |
| Tracker gained integral action | PD held a steady offset and crashed the off-nominal case at 5.3 m/s |
| Tracker bandwidth 1.5 rad/s | At 0.8 the off-nominal case still failed, at 0.61 m/s. From 1.5 up, all six thrust and gravity cases tried pass. Valid only with ideal navigation and no attitude lag |
| Commands hold force, sized for mid-interval mass | Holding force while mass falls otherwise biases acceleration |
| Guidance may be denied part of the thrust range | An optimal plan runs at the limits and leaves the tracker nothing |
| Final time is searched on propellant *needed*, with the dry-mass floor lowered | The published case is feasible for only a second or so; searching on feasibility missed it |
| Time search lives in the lab, not in G-FOLD | It works for any algorithm |
| One outcome, `target_reached`, whether or not the ground event fired | On target, contact falls microns either side of the end; two labels flipped on noise |
| `run.json` rather than Parquet | One small file both languages read. Revisit for Monte Carlo |
| Exponential-cone and CVXPY internals pinned by exact version | Residuals come from below CVXPY's public API |

## Mistakes worth remembering

- Viewer screenshots came out black. Hidden windows and shader warm-up were both blamed and both
  wrong for the headless case. Bevy matches a screenshot to a camera by the whole render target,
  scale factor included, and ours differed. The two now share one value.
- `gfold` appeared to disagree with us by 0.2%. Both converge at first order from opposite sides;
  the extrapolated limits agree.
