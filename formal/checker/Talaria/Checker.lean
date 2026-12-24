/-
The program that checks one plan. It works in exact fractions, so nothing here is rounded unless it
says so, and it needs no library: `formal/proofs/TalariaProofs/Sound.lean` proves that when it says yes, the plan is safe
at every instant, not only at its points.
-/
namespace Talaria

/-- Position, velocity or acceleration. -/
structure V where
  x : Rat
  y : Rat
  z : Rat

/-- Constant thrust acceleration `u` for `h` seconds. `lo` and `hi` are offered as bounds on its size. -/
structure Leg where
  h : Rat
  u : V
  lo : Rat
  hi : Rat

structure Plan where
  /-- From the target. -/
  r : V
  v : V
  g : V
  mass : Rat
  /-- Propellant flow per newton, s/m. -/
  thirst : Rat
  tmin : Rat
  tmax : Rat
  dry : Rat
  /-- Tangent of the glide slope's half-angle; none for "stay above the target". -/
  slope : Option Rat
  /-- How far the path may stray outside the slope, and how far it may end from the target, m. -/
  slack : Rat
  /-- How far thrust may stray, N. -/
  give : Rat
  legs : List Leg

namespace V
def add (a b : V) : V := ⟨a.x + b.x, a.y + b.y, a.z + b.z⟩
def scale (k : Rat) (a : V) : V := ⟨k * a.x, k * a.y, k * a.z⟩
def sq (a : V) : Rat := a.x * a.x + a.y * a.y + a.z * a.z
end V

/-- Inside the cone |(x, y)| ≤ t z + slack. -/
def inCone (t slack : Rat) (p : V) : Bool :=
  decide (0 ≤ t * p.z + slack) && decide (p.x * p.x + p.y * p.y ≤ (t * p.z + slack) * (t * p.z + slack))

def inSlope (p : Plan) (q : V) : Bool :=
  match p.slope with
  | some t => inCone t p.slack q
  | none => decide (0 ≤ q.z + p.slack)

/-- To fewer digits, never upwards. -/
def floorTo (q : Rat) : Rat := (q * 10 ^ 18).floor / 10 ^ 18
def ceilTo (q : Rat) : Rat := (q * 10 ^ 18).ceil / 10 ^ 18

/-- Bounds on e^-a for 0 ≤ a ≤ 1. -/
def expLow (a : Rat) : Rat := 1 / (1 + a + a * a / 2 + 2 * (a * a * a) / 9)
def expHigh (a : Rat) : Rat := 1 / (1 + a + a * a / 2)

/-- Follows the plan from (r, v), with the mass known to lie between `m` and `M`. -/
def follow (p : Plan) (r v : V) (m M : Rat) : List Leg → Bool
  | [] => decide (r.sq ≤ p.slack * p.slack) && decide (p.dry ≤ m)
  | leg :: rest =>
    let net := leg.u.add p.g
    let middle := r.add (v.scale (leg.h / 2))
    let r' := (r.add (v.scale leg.h)).add (net.scale (leg.h * leg.h / 2))
    let v' := v.add (net.scale leg.h)
    let least := p.thirst * leg.lo * leg.h
    let most := p.thirst * leg.hi * leg.h
    let m' := floorTo (m * expLow most)
    let M' := ceilTo (M * expHigh least)
    decide (0 < leg.h) && decide (0 ≤ leg.lo) && decide (0 ≤ leg.hi)
    && decide (leg.lo * leg.lo ≤ leg.u.sq) && decide (leg.u.sq ≤ leg.hi * leg.hi)
    && decide (most ≤ 1)
    && inSlope p r && inSlope p middle && inSlope p r'
    && decide (M * leg.hi ≤ p.tmax + p.give) && decide (p.tmin - p.give ≤ m' * leg.lo)
    && decide (0 ≤ m') && decide (m' ≤ m * expLow most) && decide (M * expHigh least ≤ M')
    && follow p r' v' m' M' rest

def check (p : Plan) : Bool :=
  decide (0 < p.mass) && decide (0 ≤ p.thirst) && follow p p.r p.v p.mass p.mass p.legs

end Talaria
