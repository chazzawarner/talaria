# Keep-out zones: a proposal

Nothing here is built. A keep-out zone is a space around the target that the chaser may enter only through its
approach corridor. Talaria has no such limit today: the docking corridor decides when the chaser may close in, but nothing
stops it flying beside the target, and rendezvous plans ignore the target's size.

## Where it belongs

In **rendezvous**, not docking. A zone is hundreds of metres across and going round it takes a good part of an orbit, so orbital
motion decides the path. Docking starts 5 m out, inside any real zone, in deep space.

The first scenario: start behind the target, end in front of it, with the zone in between. Today's plan is free to
go through the middle. The second ends inside the zone, through the corridor.

## What a scenario would say

```yaml
keep_out:
  radii_m: [200, 200, 200]   # along the path, across it, towards the planet
  corridor:                  # leave out for a zone nothing may enter
    axis: [1, 0, 0]          # the way out from the target
    half_angle_deg: 10
```

These numbers are placeholders. For scale, the space station has an approach ellipsoid of 4 by 2 by 2 km and a keep-out
sphere of 200 m inside it ([NASA, 2016](https://ntrs.nasa.gov/api/citations/20160014851/downloads/20160014851.pdf)).
Sources disagree on whether the 200 m is a radius or a diameter, and we have not confirmed a corridor angle. Both must come from the
station's own rules before a scenario claims to copy it.

## Steps

Each is useful alone, and each ends with evidence.

| Step | What | Done when |
|---|---|---|
| 1. The check | A run fails if the flown path enters the zone outside the corridor. The closest approach is recorded | A path crossing between two recorded rows is caught, and a planted bug in the check is too |
| 2. The drawing | Zone and corridor in Trajectory and Problem | The drawn edge is the checked edge |
| 3. The guidance | Plans go round | The flown path passes step 1; fuel is reported against the plan with no zone |
| 4. The corridor | Plans end inside the zone, through the cone | As 3, with the second scenario |
| 5. If the engine fails | After any burn, drifting stays outside | The check flies every such drift |

Step 1 comes first because it works on any algorithm, and shows whether today's plans break the limit at all.

## How guidance would go round

Staying outside a ball is not convex, so the present linear programme cannot say it directly.

| Way | For | Against |
|---|---|---|
| **A flat wall at each moment, turning round the target** | Stays a linear programme. Outside the wall is always outside the zone | The path depends on how the walls turn. The least fuel is not proved |
| Waypoints set by hand | Nothing new to solve | The user does guidance's job |
| Successive convexification | Handles any shape, and step 5 with it | Slower, and needs a good first guess |

**Recommended: the wall.** Solve, turn each wall to face the path found, and solve again until the fuel stops falling. It is a
[published method](https://arxiv.org/pdf/2107.07254), and step 5 has [one too](https://arxiv.org/html/2505.17251v1) if the wall proves
too weak for it.

Three things need care:

- **Between samples.** Walls hold at 200 moments. The path between can cut the corner, so the walls need a margin, and step 1 checks
  the path itself.
- **Proving the fuel.** Today's proof that no plan uses less fails once there is a zone. The plan without a zone is still a true lower
  bound, so the check becomes "at least that, and no more than a limit the scenario sets".
- **Real gravity.** From 1 km our plans miss by 2.8 m, since they use linear gravity. The margin must cover that.

`talaria verify` would search for starts and errors that break the zone. The geometry (outside the wall means outside the
zone) is small enough to prove in Lean.

## To decide

1. **Shape.** Recommended: a sphere or ellipsoid. A box is easy to add to the check later, but has corners to plan round.
2. **How far to go.** Recommended: steps 1 to 4, then look at the result before step 5.
