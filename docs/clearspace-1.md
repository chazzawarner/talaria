# ClearSpace-1 catches PROBA-1

**This has not been flown.** As of 24 December 2026 the servicer is not built, and ESA plans to launch it in 2030. It is to be the first to
catch a satellite that was never meant to be caught, and take it down. `scenarios/clearspace_1_proba_1.yaml` flies the catch: from 10 m
behind, round to match the target's tumble, in to 20 cm, four arms closed, and the pair brought to rest.

    uv run talaria run scenarios/clearspace_1_proba_1.yaml

In `scenarios/clearspace_1_too_fast.yaml` the target tumbles at 5°/s, not 3. It is meant to fail. The approach is still faultless, and one
arm then jams on the target's edge.

**The plan** ([ESA, November 2026](https://www.esa.int/articles/about-us/directorates/operations/space-safety/clean-space/clearspace-1-ready-to-be-built)):
OHB builds the servicer, with ClearSpace. The target is PROBA-1, launched in 2001. It was to be a rocket part until debris hit that in 2023.
How the catch goes is from OHB's papers of [2025](https://conference.sdo.esoc.esa.int/proceedings/sdc9/paper/317/SDC9-paper317.pdf)
and [July 2026](https://indico.esa.int/event/644/contributions/12346/). The servicer holds 10 m off, moves in along a line fixed in
the tumbling target, and **lets go of its controls when the arms start to close**. Two long arms reach along the target's sides and bend behind it. Two short ones block the other sides.

## The questions, and the answers

**How fast a tumble can be caught?** 4°/s here, on this line of tumble. The mission is designed for 3.

| Tumble | Outcome | Hardest push of an arm | Propellant |
|---|---|---|---|
| 0°/s | Held | 113 N | 0.11 kg |
| 2°/s | Held | 76 N | 0.15 kg |
| 3°/s, the scenario | Held | 138 N | 0.24 kg |
| 4°/s | Held | 165 N | 0.32 kg |
| 4.5°/s | Jams | | 0.34 kg |
| 6°/s | Jams | | 0.48 kg |
| 6.5°/s | Jams, and the approach is 1 cm outside its limit too | | 0.55 kg |

One flight at each rate. The line matters too: at 5°/s about the approach line it is held, about one line across it is held but pressed with 224 N, and about the
other it jams.

What fails is not the approach but the seconds after the controls are let go. The servicer flies straight on, and the target turns away beneath it. A sum by hand
gives how far it slides sideways in a time *t*, at a turn rate *ω*, from a distance *d*, closing at a speed *v*:

    v ω t² − d (ω t)³ / 3

**So the slow approach is itself most of the trouble.** At 5°/s the first part is 17 cm after 8 s and the second 7 cm the other way. That suggests two
cures, and both work at 5°/s:

| At 5°/s | Outcome | Hardest push of an arm |
|---|---|---|
| As planned: closing at 3 cm/s, controls off at the trigger | Jams | 94 N |
| Controls on until the first touch | Held | 199 N |
| Closing at 1 cm/s | Held | 173 N |

The limit is 200 N, and at 1.5 cm/s it was 208 N, so neither has much room. Nobody has suggested to us that the real craft needs either.

**What does matching a tumble cost?** 0.24 kg of propellant, of about 90 on board. The servicer has to be pushed round in a circle all the way in, with 2.9 N here and 5.6 N at 5°/s.

**Is a target held by friction and motors alone held well enough?** Yes. No latch is ever closed, here or on the real craft. While the thrusters stop the
pair, the target slips 0.13 mm.

**What if one arm is late?** By 6 or 9 s, the target is touched before it is caged. It is still caught, but askew, and slips while the pair is stopped. The run fails.

## What can be compared

No flight exists to compare with. These are the nearest things.

| | Others | Flown here | Is the match by construction? |
|---|---|---|---|
| Masses, sizes, orbit | OHB and ESA | The same | Yes |
| Tumble that can be caught | [3°/s](https://conference.sdo.esoc.esa.int/proceedings/sdc9/paper/317/SDC9-paper317.pdf), by design | 3°/s passes, 5°/s does not | Partly: the arms, their speed and the approach are chosen |
| Order of events | Hold, match, go in, controls off, close, stop | The same | Yes |
| Size with all out | 3.9 by 3.9 by 2.5 m, OHB | As drawn, the same | Yes |
| Push on the way in | 1% off: Newton in turning axes, by hand | 2.88 N, 5.55 N | No |
| Slide after letting go | 5.9 and 13.3 cm: straight lines, by hand | 5.2 and 14.5 cm | No. The arms' own swing is left out of the sum |
| The tumble itself | Euler's equations, solved apart from the simulator | The same | No |
| Time to stop the pair | [Half a day at most](https://publications.spaceops.org/2025/download_by_id.php?id=0396), a requirement | 68 s | No, but our rate of slowing is chosen |

**A stand-in that was studied.** In a [simulation at DLR](https://elib.dlr.de/189351/1/Vijayan_icra22.pdf) a 700 kg servicer holds a 200 kg client turning at 10°/s, and
stops it while keeping the contact force low. It holds a grapple point and starts after the catch, so its numbers do not carry over.

**Real catches of craft not built for it** went by hand. In 1992 a bar made to catch [Intelsat VI](https://www.americaspace.com/2017/05/07/baptism-of-fire-25-years-since-the-dramatic-rescue-mission-of-sts-49-part-2/)
only made it wobble until three astronauts took hold of it. That is what the cage is for: nothing here is touched until it cannot leave.

## Where the numbers come from

| | |
|---|---|
| **Published** | Servicer 600 kg with propellant, four arms, two of them of one link; PROBA-1 95.18 kg, 60 by 60 by 80.5 cm; 3°/s; the 10 m hold; orbit, 6,912.49 km from the Earth's centre, the middle of three predictions, taken as a circle; controls off at the trigger |
| **Measured by us from published pictures** | The proportions of the servicer's body, and how its arms fold round the target |
| **Inferred** | Both craft's inertia, from size and mass; specific impulse 220 s, from 350 m/s on 90 kg of propellant |
| **Chosen** | The line PROBA-1 turns about, its uneven inertia and off-centre mass; the arms' lengths, joints, motors and timing; thruster places, directions and 5 N; friction 0.3; closing at 3 cm/s; the trigger at 20 cm; how fast the pair is stopped; every control bandwidth; what the flight software believes of the target, a tenth too heavy |

**Not known at all.** How PROBA-1 really turns: we found no measurement. How hard it may be pressed: OHB says that its limit is kept, not what it is.

## Limits, and why

Set before the results they judge, and not changed since.

| Check | Limit | Why | Flown |
|---|---|---|---|
| Off the way in, at the trigger | 5 cm, 3° | The cage leaves 8.6 cm beside the target, and 3° moves its corners by 3 cm more | 0.1 cm, 0.06° |
| Moving sideways, turning unmatched | 2 cm/s, 0.3°/s | At 2 cm/s the target crosses that room in the 4 s that a cage takes to close | 0.03 cm/s, 0.02°/s |
| Touched before it is caged | Never | One touch sends a loose target away | Never |
| Hooks behind the target | All | Or it is not caught | All |
| An arm's push | 200 N | Chosen, as PROBA-1's own limit is not published. A fifth of its weight on the ground | 138 N |
| Still in the arms before the pair is moved | 1 mm/s, 0.1°/s | Below what slipping could hide in | 0.004 mm/s, 0.0009°/s |
| Slip while the pair is stopped | 5 mm, 0.5° | A grip that creeps does not last the months down | 0.13 mm, 0.008° |
| Pair's attitude | 5° | As for [refuelling](starship-refuelling.md) | 0.35° |
| Turning at the end | 0.05°/s | Twice what the shortest pair of pulses gives | 0.013°/s |
| Momentum unaccounted for | A millionth of what is exchanged | Rounding, with room | 40% of the limit |
| Half the step | 0.05 s, 5 mm, 0.5° | Well under the room in the cage and the limits above | 1 ms, 0.02 mm, 0.004° |

**One yardstick was corrected.** "What is exchanged" came from docking, where it is the closing speed times mass. Two craft that circle each other have
much more speed between them than that, so the yardstick now counts it. The share, a millionth, is as it was.

**One limit is not steady.** The hardest push is a knock, averaged over 20 ms. It rises and falls with the tumble in no order, and at 5°/s with the controls on
it is 171 N or 199 N as the contact step is 2 ms or 0.5 ms. Read it as a size, not a figure.

**Two things went wrong and were put right.**

- The arms first stopped where they were told, just clear of the target, which then crept about between them for 20 s. They are now told to close further than they can, and their motors' limits set the grip.
- The first load on the target came from looking at MuJoCo's contacts between steps, and missed up to 30% of a knock. It is now taken from how the target's own motion changes.

## Where Talaria falls short

**What it lacked, and what was added.**

| Added | Where | For the next scenario |
|---|---|---|
| What one touching body feels from another: `Scene.touch` | `packages/basilisk/` | Rover wheels on ground, legs, anything held |
| Jointed arms, with motors that can be overpowered | `packages/lab/src/talaria_lab/arms.py` | Masts, wheels let down, anything that unfolds |
| Foreseeing a tumble, meeting it, and stopping the pair | `packages/lab/src/talaria_lab/tumbling.py` | Other captures |
| Steering by the whole inertia: `steering_torque` | `packages/lab/src/talaria_lab/proximity.py` | Any craft with thrusters |
| The slip of something held | `_Grip` in `packages/lab/src/talaria_lab/problems/orbital_capture.py` | Anything carried |
| Craft with joints drawn from the record | `ui/src/panels/ClearSpace.tsx` | The same as arms |

**Against [the rule on physics](adr/0011-basilisk-boundary.md): one small strain.** Basilisk and MuJoCo move everything, contact and friction too. An arm's motor is
MuJoCo's spring and damper, and our lab moves the point where the spring rests, every 20 ms, so that it never pulls beyond its torque.
Between those moments the limit is not held exactly. MuJoCo can limit a motor itself, and that belongs with the ADR's open item on throttles and flaps.
No force of ours was added.

**What is still missing.**

- **Seeing.** Navigation is perfect. The real craft must find the attitude of a dark, turning box with cameras and lidar, and that is the hard part.
- **Force control.** The real arms limit their force by feeling it. Ours follow a timetable, with motors that give way.
- **Arms that bend, joints with play, and arms that touch each other.** All are ignored.
- **A target that is not a plain box.** PROBA-1 has a launch ring, cameras and openings. The ring is drawn, and arms and deck ignore it.
- **Panels that swing.** Six of them are rigid here.
- **Air and gravity that turn the craft.** Both are small for five minutes, and not for the way down.
- **Giving up and trying again.** The mission plans a rehearsal and three attempts. Here one miss ends the run.
- **The way there and the way down.** Rendezvous, the drop to 350 km and the fall are not flown.
- **Choices in New Run.** Numbers can be changed there. Whether the servicer steers while its arms close cannot, so it needs a file.
- **One flight, not a thousand.** One tumble at each rate says little about how often it would be caught.

## What is drawn and not simulated

The legend says "Planned, Not Flown" and "Tumble Invented", and a hover says more. [ClearSpace-1](../assets/vehicles/clearspace_1/README.md) and
[PROBA-1](../assets/vehicles/proba_1/README.md) are drawn by eye from ESA's pictures. Both lists of guesses are there. Exhaust is drawn larger than life, and
clouds and light are invented.
