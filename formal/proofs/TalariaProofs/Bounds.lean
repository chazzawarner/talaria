/-
Claims 1 and 2 of docs/verification.md: the two ways G-FOLD replaces the upper thrust bound, which is
not convex, by a straight line. Both are about the mathematics in docs/math/pdg.md, not about our code.
-/
import Mathlib

namespace Talaria
open Real

/-- The tangent bound is safe: thrust that keeps to the tangent, about any point, keeps to the engine's
true limit. `s` is thrust over starting mass, and `z` the logarithm of the share of mass left. -/
theorem tangent_safe (tmax s z z₀ : ℝ) (hT : 0 ≤ tmax)
    (h : s ≤ tmax * (exp (-z₀) * (1 - (z - z₀)))) : s ≤ tmax * exp (-z) := by
  refine h.trans (mul_le_mul_of_nonneg_left ?_ hT)
  have split : exp (-z) = exp (-z₀) * exp (-(z - z₀)) := by rw [← exp_add]; ring_nf
  rw [split]
  refine mul_le_mul_of_nonneg_left ?_ (exp_pos _).le
  linarith [add_one_le_exp (-(z - z₀))]

/-- The chord bound is generous: whatever the engine can do, the chord allows. So if the problem with
the chord has no solution, nor has the original. -/
theorem chord_generous (tmax s z lo hi : ℝ) (hT : 0 ≤ tmax) (hlt : lo < hi)
    (h₁ : lo ≤ z) (h₂ : z ≤ hi) (h : s ≤ tmax * exp (-z)) :
    s ≤ tmax * (exp (-lo) + (exp (-hi) - exp (-lo)) / (hi - lo) * (z - lo)) := by
  refine h.trans (mul_le_mul_of_nonneg_left ?_ hT)
  have width : 0 < hi - lo := by linarith
  have key := convexOn_exp.2 (Set.mem_univ (-lo)) (Set.mem_univ (-hi))
    (div_nonneg (by linarith : 0 ≤ hi - z) width.le) (div_nonneg (by linarith : 0 ≤ z - lo) width.le)
    (by field_simp; ring)
  simp only [smul_eq_mul] at key
  have here : (hi - z) / (hi - lo) * -lo + (z - lo) / (hi - lo) * -hi = -z := by field_simp; ring
  rw [here] at key
  refine key.trans (le_of_eq ?_)
  field_simp
  ring

end Talaria
