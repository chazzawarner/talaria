# Powered descent guidance

## Problem

Frame `mars_local_enu`: flat, inertial, z up. State $r, v, m$; control $T$.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../images/powered-descent-dark.svg">
  <img src="../images/powered-descent-light.svg" alt="A lander above its target, inside the glide-slope cone of half-angle theta, with thrust T tilted phi from vertical">
</picture>

```math
\begin{aligned}
\text{minimise}\quad & m(0) - m(t_f) \\
\text{subject to}\quad & \dot r = v, \qquad \dot v = g + \frac{T}{m}, \qquad \dot m = -\alpha \lVert T \rVert, \qquad \alpha = \frac{1}{I_{sp}\, g_0} \\
& r(0),\ v(0),\ m(0) \text{ given}, \qquad r(t_f),\ v(t_f) \text{ at the target}, \qquad m(t_f) \ge m_{\text{dry}} \\
& T_{\min} \le \lVert T \rVert \le T_{\max} \\
& \lVert r_{xy} \rVert \le r_z \tan\theta && \text{glide slope, half-angle } \theta \text{ from vertical, apex at the target} \\
& \lVert v \rVert \le V_{\max}, \qquad T_z \ge \lVert T \rVert \cos\phi && \text{optional}
\end{aligned}
```

$t_f$ is fixed in each solve and searched outside. $T_{\min} > 0$ makes the problem non-convex.

## Convexification

Following Açıkmeşe and Ploen (2007, doi 10.2514/1.27553) and Blackmore, Açıkmeşe and Scharf
(2010, doi 10.2514/1.47202): $z = \ln(m/m_0)$, $u = T/m$, and a slack $\sigma \ge \lVert u \rVert$. Then

```math
\begin{aligned}
& \dot r = v, \qquad \dot v = g + u, \qquad \dot z = -\alpha\sigma && \text{linear} \\
& \lVert u \rVert \le \sigma && \text{second-order cone} \\
& T_{\min}\, e^{-z} \le m_0\, \sigma \le T_{\max}\, e^{-z} && \text{bounds}
\end{aligned}
```

The relaxation is lossless when $\lVert u \rVert = \sigma$ at the optimum. The papers prove this under stated
conditions. We do not rely on that: every solution reports its largest gap,
$(\sigma - \lVert u \rVert) m / T_{\max}$, and is refused above $10^{-4}$. Observed gaps are below $10^{-5}$.

**Lower bound.** $e^{-z}$ is convex, so the constraint is convex as it stands. It is passed to
Clarabel as an exponential cone, with no approximation.

**Upper bound.** Not convex, so it is bracketed.

- *Chord.* A convex function lies below its chord. Over the reachable range of $z$, replacing $e^{-z}$
  with the chord admits every feasible point and some others. If this problem is infeasible, so
  is the original transcription. Otherwise its fuel is a lower bound.
- *Tangent.* $e^{-z} \ge e^{-\hat z}(1 - (z - \hat z))$ for any $\hat z$. Every point satisfying the tangent version
  satisfies the true bound. Moving $\hat z$ to the last solution keeps that solution feasible, so
  repeated passes cannot get worse.

`refined` solves the chord problem, then tangent passes from its mass history until the gain is
under 1 g. The two together show how much the approximation can cost: at most 0.05 kg in the
demo and paper cases. `paper` is the published form: one pass, tangent above, quadratic Taylor
below, expanded about the full-thrust mass history.

Lean proves both bounds, in [`Bounds.lean`](../../formal/proofs/TalariaProofs/Bounds.lean). The bracket is a statement about
the discretised problem, not the continuous one.

## Discretisation

$N$ equal intervals with constant $u$ and $\sigma$. The state recursion is then exact, so there is no
integration error to refine away; $N$ affects only how finely thrust can switch. In the paper's
case fuel converges from above at first order.

Constraints hold for all time, not only at nodes:

- *Thrust.* $T = um$ with $u$ constant and $m$ falling. The maximum is enforced at the start of each
  interval, the minimum at the end.
- *Speed.* $v(t)$ is linear and the ball is convex, so the nodes suffice.
- *Tilt.* $u$ is constant.
- *Glide slope.* $r(t)$ is a quadratic Bézier curve with control points $r_k$, $r_k + h v_k/2$ and
  $r_{k+1}$, where $h$ is the interval. A cone containing all three contains the arc. This is
  slightly conservative.

Lean proves the thrust and glide-slope rules, in [`Sound.lean`](../../formal/proofs/TalariaProofs/Sound.lean).

Scaling: length $\lVert r(0) - r_{\text{target}} \rVert$, acceleration $\lVert g \rVert$, mass $m_0$.

## The published benchmark

Blackmore et al. (2010), Section V.A, 55 points: case 1 needs 399.4 kg at $t_f = 78.4$ s with 400 kg
aboard. Case 2 is infeasible with 400 kg and needs at least 414 kg.

With $\alpha = 4.53 \times 10^{-4}$ s/m as printed, our optimum is 361.8 kg for case 1 and 375.7 kg for case 2.
Both are about 10% low. The paper's thrust bounds, 4972 N and 13260 N, equal
$6 \times 3.1\ \text{kN} \times \cos 27^\circ$ times 0.3 and 0.8. They describe the *net* thrust of
six canted engines. Propellant flow per net newton should then be $1/(I_{sp} g_0 \cos 27^\circ) = 5.08 \times 10^{-4}$ s/m; the printed value is $1/(225 g_0)$,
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
