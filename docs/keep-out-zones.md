# Keep-out zones: a proposal

Nothing here is built. A keep-out zone is a space the vehicle must not enter. A zone is part of a problem, like a
glide slope or a tilt limit: the scenario states it, guidance plans within it, and the app draws it. If a problem has no
zone, nothing is drawn or checked.

```yaml
keep_out:
  radius_m: 200     # a sphere round the target
```

| Part | What changes |
|---|---|
| Problem | An optional zone, passed to guidance with the other limits. `describe` prints it as one more line |
| Guidance | An algorithm that can plan round a zone does. One that cannot refuses the problem, so a zone is never ignored |
| Checks | The plan and the flight stay outside, as with every other limit |
| App | The zone, drawn from the scenario, in Trajectory and Problem |

The first use is rendezvous, since docking starts 5 m from the target, inside any real zone. `hcw` would need to learn to go round:
staying outside a sphere is not convex, but a flat wall that turns round the target keeps it a linear programme
([published method](https://arxiv.org/pdf/2107.07254)).

Other shapes, a corridor through the zone, and staying clear after an engine failure can wait until a problem needs them.
