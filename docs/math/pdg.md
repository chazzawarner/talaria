# Powered descent guidance

## Problem

Frame `mars_local_enu`: flat, inertial, z up. State r, v, m; control T.

    minimise  m(0) - m(tf)
    r' = v,  v' = g + T/m,  m' = -α|T|,  α = 1/(Isp g0)
    r(0), v(0), m(0) given;  r(tf), v(tf) at target;  m(tf) ≥ m_dry
    Tmin ≤ |T| ≤ Tmax
    |r_xy| ≤ tan(θ) r_z            glide slope, half-angle θ from vertical, apex at target
    |v| ≤ Vmax,  T_z ≥ cos(φ)|T|   optional

tf is fixed in each solve and searched outside. `Tmin > 0` makes the problem non-convex.

## Convexification

Following Açıkmeşe and Ploen (2007, doi 10.2514/1.27553) and Blackmore, Açıkmeşe and Scharf
(2010, doi 10.2514/1.47202): z = ln(m/m0), u = T/m, and a slack σ ≥ |u|. Then

    r' = v,  v' = g + u,  z' = -ασ        linear
    |u| ≤ σ                               second-order cone
    Tmin e^-z ≤ m0 σ ≤ Tmax e^-z          bounds

The relaxation is lossless when |u| = σ at the optimum. The papers prove this under stated
conditions. We do not rely on that: every solution reports its largest gap, (σ - |u|)m / Tmax,
and is refused above 1e-4. Observed gaps are below 1e-5.

**Lower bound.** e^-z is convex, so the constraint is convex as it stands. It is passed to
Clarabel as an exponential cone, with no approximation.

**Upper bound.** Not convex, so it is bracketed.

- *Chord.* A convex function lies below its chord. Over the reachable range of z, replacing e^-z
  with the chord admits every feasible point and some others. If this problem is infeasible, so
  is the original transcription. Otherwise its fuel is a lower bound.
- *Tangent.* e^-z ≥ e^-ẑ(1 - (z - ẑ)) for any ẑ. Every point satisfying the tangent version
  satisfies the true bound. Moving ẑ to the last solution keeps that solution feasible, so
  repeated passes cannot get worse.

`refined` solves the chord problem, then tangent passes from its mass history until the gain is
under 1 g. The two together show how much the approximation can cost: at most 0.05 kg in the
demo and paper cases. `paper` is the published form: one pass, tangent above, quadratic Taylor
below, expanded about the full-thrust mass history.

The bracket is a statement about the discretised problem, not the continuous one.

## Discretisation

N equal intervals with constant u and σ. The state recursion is then exact, so there is no
integration error to refine away; N affects only how finely thrust can switch. In the paper's
case fuel converges from above at first order.

Constraints hold for all time, not only at nodes:

- *Thrust.* T = um with u constant and m falling. The maximum is enforced at the start of each
  interval, the minimum at the end.
- *Speed.* v(t) is linear and the ball is convex, so the nodes suffice.
- *Tilt.* u is constant.
- *Glide slope.* r(t) is a quadratic Bézier curve with control points r_k, r_k + h v_k/2 and
  r_{k+1}. A cone containing all three contains the arc. This is slightly conservative.

Scaling: length |r0 - target|, acceleration |g|, mass m0.

## The published benchmark

Blackmore et al. (2010), Section V.A, 55 points: case 1 needs 399.4 kg at tf = 78.4 s with 400 kg
aboard. Case 2 is infeasible with 400 kg and needs at least 414 kg.

With α = 4.53e-4 s/m as printed, our optimum is 361.8 kg for case 1 and 375.7 kg for case 2.
Both are about 10% low. The paper's thrust bounds, 4972 N and 13260 N, equal 6 × 3.1 kN ×
cos 27° × {0.3, 0.8}. They describe the *net* thrust of six canted engines. Propellant flow per
net newton should then be 1/(Isp g0 cos 27°) = 5.08e-4 s/m; the printed value is 1/(225 g0),
without the cant. With the corrected constant:

| | Paper | Here, 54 intervals |
|---|---|---|
| Case 1 propellant | 399.4 kg | 399.57 kg at 78.4 s |
| Case 1 best time | 78.4 s, to within 3 s | 78.3 s |
| Case 2 with 400 kg | infeasible | infeasible at every time tried, 70 to 94 s |
| Case 2 propellant needed | at least 414 kg | 414.6 kg |

One constant explains all four, so we use it. It remains our inference: the authors have not
confirmed it, and the engine count, 3.1 kN and 27° are recalled from the 2007 vehicle, not read
from a source we hold. The arithmetic above is what supports them.
