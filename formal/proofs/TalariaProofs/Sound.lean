/-
If `Talaria.check` accepts a plan, the plan is safe at every instant. This includes claims 3 and 4 of
docs/verification.md: the glide slope between points, and thrust across an interval.

It is about the plan as written in the file and the equations below. It says nothing about the flight,
about how the file was made, or about whether a point mass is a good picture of a lander.
-/
import Mathlib
import Talaria.Checker

namespace Talaria
open Real

/-- A point, velocity or acceleration in real numbers. -/
structure R3 where
  x : ℝ
  y : ℝ
  z : ℝ

noncomputable section

def V.real (a : V) : R3 := ⟨a.x, a.y, a.z⟩

/-- Where constant acceleration `a` leads in `t` seconds. -/
def moved (r v a : R3) (t : ℝ) : R3 :=
  ⟨r.x + v.x * t + a.x * t ^ 2 / 2, r.y + v.y * t + a.y * t ^ 2 / 2, r.z + v.z * t + a.z * t ^ 2 / 2⟩
def sped (v a : R3) (t : ℝ) : R3 := ⟨v.x + a.x * t, v.y + a.y * t, v.z + a.z * t⟩

/-- The size of the thrust acceleration. -/
def Leg.size (l : Leg) : ℝ := √((l.u.x : ℝ) ^ 2 + (l.u.y : ℝ) ^ 2 + (l.u.z : ℝ) ^ 2)
/-- Thrust acceleration and gravity together. -/
def Leg.net (p : Plan) (l : Leg) : R3 := ⟨l.u.x + p.g.x, l.u.y + p.g.y, l.u.z + p.g.z⟩
/-- Mass after `t` seconds of m' = -thirst |T| with T = m u: the exact solution. -/
def burnt (p : Plan) (l : Leg) (m t : ℝ) : ℝ := m * exp (-(p.thirst * l.size * t))

/-- Inside the glide slope, or above the target if there is none. -/
def InSlope (p : Plan) (q : R3) : Prop :=
  match p.slope with
  | some t => √(q.x ^ 2 + q.y ^ 2) ≤ t * q.z + p.slack
  | none => 0 ≤ q.z + p.slack

/-- What a safe plan is: at every instant of every leg the lander is inside the slope and its thrust
within the engine's limits; and it ends at the target with its dry mass still there. -/
def Safe (p : Plan) (r v : R3) (m : ℝ) : List Leg → Prop
  | [] => r.x ^ 2 + r.y ^ 2 + r.z ^ 2 ≤ (p.slack : ℝ) ^ 2 ∧ (p.dry : ℝ) ≤ m
  | l :: rest =>
    (∀ t : ℝ, 0 ≤ t → t ≤ l.h →
      InSlope p (moved r v (l.net p) t)
      ∧ burnt p l m t * l.size ≤ p.tmax + p.give
      ∧ p.tmin - p.give ≤ burnt p l m t * l.size)
    ∧ Safe p (moved r v (l.net p) l.h) (sped v (l.net p) l.h) (burnt p l m l.h) rest

/-! ### A cone is convex, so a parabola stays in one that holds its three control points -/

lemma cross_le {x₁ y₁ c₁ x₂ y₂ c₂ : ℝ} (h₁ : 0 ≤ c₁) (h₂ : 0 ≤ c₂)
    (k₁ : x₁ ^ 2 + y₁ ^ 2 ≤ c₁ ^ 2) (k₂ : x₂ ^ 2 + y₂ ^ 2 ≤ c₂ ^ 2) :
    x₁ * x₂ + y₁ * y₂ ≤ c₁ * c₂ := by
  apply le_of_sq_le_sq _ (mul_nonneg h₁ h₂)
  calc (x₁ * x₂ + y₁ * y₂) ^ 2 ≤ (x₁ ^ 2 + y₁ ^ 2) * (x₂ ^ 2 + y₂ ^ 2) := by
        nlinarith [sq_nonneg (x₁ * y₂ - y₁ * x₂)]
    _ ≤ c₁ ^ 2 * c₂ ^ 2 := by gcongr
    _ = (c₁ * c₂) ^ 2 := by ring

lemma cone_mix {x₀ y₀ c₀ x₁ y₁ c₁ x₂ y₂ c₂ a b c : ℝ} (ha : 0 ≤ a) (hb : 0 ≤ b) (hc : 0 ≤ c)
    (h₀ : 0 ≤ c₀) (h₁ : 0 ≤ c₁) (h₂ : 0 ≤ c₂) (k₀ : x₀ ^ 2 + y₀ ^ 2 ≤ c₀ ^ 2)
    (k₁ : x₁ ^ 2 + y₁ ^ 2 ≤ c₁ ^ 2) (k₂ : x₂ ^ 2 + y₂ ^ 2 ≤ c₂ ^ 2) :
    √((a * x₀ + b * x₁ + c * x₂) ^ 2 + (a * y₀ + b * y₁ + c * y₂) ^ 2)
      ≤ a * c₀ + b * c₁ + c * c₂ := by
  apply Real.sqrt_le_iff.mpr
  refine ⟨by positivity, ?_⟩
  have m₀₁ := mul_le_mul_of_nonneg_left (cross_le h₀ h₁ k₀ k₁) (mul_nonneg ha hb)
  have m₀₂ := mul_le_mul_of_nonneg_left (cross_le h₀ h₂ k₀ k₂) (mul_nonneg ha hc)
  have m₁₂ := mul_le_mul_of_nonneg_left (cross_le h₁ h₂ k₁ k₂) (mul_nonneg hb hc)
  have n₀ := mul_le_mul_of_nonneg_left k₀ (sq_nonneg a)
  have n₁ := mul_le_mul_of_nonneg_left k₁ (sq_nonneg b)
  have n₂ := mul_le_mul_of_nonneg_left k₂ (sq_nonneg c)
  nlinarith

/-- The checker's test at a point, in real numbers. -/
lemma inCone_real {t s : ℚ} {q : V} (h : inCone t s q = true) :
    (0 : ℝ) ≤ t * q.z + s ∧ (q.x : ℝ) ^ 2 + (q.y : ℝ) ^ 2 ≤ (t * q.z + s) ^ 2 := by
  simp only [inCone, Bool.and_eq_true, decide_eq_true_eq] at h
  refine ⟨by exact_mod_cast h.1, ?_⟩
  have := (Rat.cast_le (K := ℝ)).mpr h.2
  push_cast at this
  nlinarith

/-- Claim 3. The start, the middle control point and the end are enough. -/
lemma slope_between {p : Plan} {r v n : V} {h : ℚ} (hh : 0 < h)
    (k₀ : inSlope p r = true) (k₁ : inSlope p (r.add (v.scale (h / 2))) = true)
    (k₂ : inSlope p ((r.add (v.scale h)).add (n.scale (h * h / 2))) = true)
    {t : ℝ} (t₀ : 0 ≤ t) (t₁ : t ≤ h) : InSlope p (moved r.real v.real n.real t) := by
  have hr : (0 : ℝ) < h := by exact_mod_cast hh
  obtain ⟨s, rfl⟩ : ∃ s, t = s * h := ⟨t / h, by field_simp⟩
  have s₀ : 0 ≤ s := by by_contra c; push Not at c; nlinarith
  have s₁ : 0 ≤ 1 - s := by by_contra c; push Not at c; nlinarith
  unfold inSlope at k₀ k₁ k₂
  unfold InSlope
  cases hs : p.slope with
  | some w =>
    simp only [hs] at k₀ k₁ k₂ ⊢
    obtain ⟨a₀, b₀⟩ := inCone_real k₀
    obtain ⟨a₁, b₁⟩ := inCone_real k₁
    obtain ⟨a₂, b₂⟩ := inCone_real k₂
    have mix := cone_mix (sq_nonneg (1 - s)) (by positivity : 0 ≤ 2 * s * (1 - s)) (sq_nonneg s)
      a₀ a₁ a₂ b₀ b₁ b₂
    simp only [V.add, V.scale] at mix
    push_cast at mix
    simp only [moved, V.real]
    convert mix using 1
    · congr 1; ring
    · ring
  | none =>
    simp only [hs, decide_eq_true_eq] at k₀ k₁ k₂ ⊢
    have c₀ : (0 : ℝ) ≤ r.z + p.slack := by exact_mod_cast k₀
    have c₁ := (Rat.cast_le (K := ℝ)).mpr k₁
    have c₂ := (Rat.cast_le (K := ℝ)).mpr k₂
    simp only [V.add, V.scale] at c₁ c₂
    push_cast at c₁ c₂
    simp only [moved, V.real]
    nlinarith [mul_nonneg (sq_nonneg (1 - s)) c₀, mul_nonneg (mul_nonneg s₀ s₁) c₁,
      mul_nonneg (sq_nonneg s) c₂]

/-! ### Bounds on e^-a that need no rounding -/

lemma exp_high {a : ℝ} (h : 0 ≤ a) : exp (-a) ≤ 1 / (1 + a + a * a / 2) := by
  rw [exp_neg, ← one_div]
  apply one_div_le_one_div_of_le (by positivity)
  nlinarith [quadratic_le_exp_of_nonneg h]

lemma exp_low {a : ℝ} (h : 0 ≤ a) (h₁ : a ≤ 1) :
    1 / (1 + a + a * a / 2 + 2 * (a * a * a) / 9) ≤ exp (-a) := by
  rw [exp_neg, ← one_div]
  apply one_div_le_one_div_of_le (exp_pos a)
  have := exp_bound' h h₁ (n := 3) (by norm_num)
  norm_num [Finset.sum_range_succ, Nat.factorial] at this
  nlinarith

/-! ### One leg -/

lemma size_between {l : Leg} (h₁ : 0 ≤ l.hi) (k₀ : l.lo * l.lo ≤ l.u.sq)
    (k₁ : l.u.sq ≤ l.hi * l.hi) : (l.lo : ℝ) ≤ l.size ∧ l.size ≤ l.hi := by
  have c₀ := (Rat.cast_le (K := ℝ)).mpr k₀
  have c₁ := (Rat.cast_le (K := ℝ)).mpr k₁
  simp only [V.sq] at c₀ c₁
  push_cast at c₀ c₁
  constructor
  · exact Real.le_sqrt_of_sq_le (by nlinarith)
  · exact Real.sqrt_le_iff.mpr ⟨by exact_mod_cast h₁, by nlinarith⟩

lemma size_nonneg (l : Leg) : 0 ≤ l.size := Real.sqrt_nonneg _

/-- What the checker follows is what the lander does, and its mass stays between the two bounds. -/
theorem follow_sound (p : Plan) (hα : 0 ≤ p.thirst) (legs : List Leg) :
    ∀ (r v : V) (m M : ℚ) (mass : ℝ), 0 ≤ m → (m : ℝ) ≤ mass → mass ≤ M →
      follow p r v m M legs = true → Safe p r.real v.real mass legs := by
  induction legs with
  | nil =>
    intro r v m M mass _ hm _ h
    simp only [follow, Bool.and_eq_true, decide_eq_true_eq] at h
    have c := (Rat.cast_le (K := ℝ)).mpr h.1
    simp only [V.sq] at c
    have d := (Rat.cast_le (K := ℝ)).mpr h.2
    push_cast at c
    simp only [Safe, V.real]
    exact ⟨by nlinarith, d.trans hm⟩
  | cons l rest ih =>
    intro r v m M mass m₀ hm hM h
    simp only [follow, Bool.and_eq_true, decide_eq_true_eq] at h
    obtain ⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨hh, lo₀⟩, hi₀⟩, sq₀⟩, sq₁⟩, most₁⟩, in₀⟩, in₁⟩, in₂⟩, top⟩, bottom⟩, next₀⟩,
      down⟩, up⟩, tail⟩ := h
    obtain ⟨s₀, s₁⟩ := size_between hi₀ sq₀ sq₁
    have hhr : (0 : ℝ) < l.h := by exact_mod_cast hh
    have hαr : (0 : ℝ) ≤ p.thirst := by exact_mod_cast hα
    have lo₀r : (0 : ℝ) ≤ l.lo := by exact_mod_cast lo₀
    have hi₀r : (0 : ℝ) ≤ l.hi := by exact_mod_cast hi₀
    have m₀r : (0 : ℝ) ≤ m := by exact_mod_cast m₀
    have mass₀ : 0 ≤ mass := m₀r.trans hm
    have M₀ : (0 : ℝ) ≤ M := mass₀.trans hM
    have most₁r := (Rat.cast_le (K := ℝ)).mpr most₁
    push_cast at most₁r
    -- The mass at the end of the leg.
    have least : (p.thirst * l.lo * l.h : ℝ) ≤ p.thirst * l.size * l.h := by gcongr
    have most : p.thirst * l.size * l.h ≤ (p.thirst * l.hi * l.h : ℝ) := by gcongr
    have endLow : ((floorTo (m * expLow (p.thirst * l.hi * l.h)) : ℚ) : ℝ) ≤ burnt p l mass l.h := by
      refine ((Rat.cast_le (K := ℝ)).mpr down).trans ?_
      simp only [expLow, burnt]
      push_cast
      refine mul_le_mul hm ?_ (by positivity) mass₀
      exact (exp_low (by positivity) most₁r).trans (exp_le_exp.mpr (by linarith))
    have endHigh : burnt p l mass l.h ≤ ((ceilTo (M * expHigh (p.thirst * l.lo * l.h)) : ℚ) : ℝ) := by
      refine le_trans ?_ ((Rat.cast_le (K := ℝ)).mpr up)
      simp only [expHigh, burnt]
      push_cast
      refine mul_le_mul hM ?_ (exp_pos _).le M₀
      exact (exp_le_exp.mpr (by linarith)).trans (exp_high (by positivity))
    simp only [Safe]
    have net : l.net p = (l.u.add p.g).real := by simp [Leg.net, V.add, V.real]
    constructor
    · intro t t₀ t₁
      refine ⟨by rw [net]; exact slope_between hh in₀ in₁ in₂ t₀ t₁, ?_, ?_⟩
      · -- Claim 4: thrust is greatest where the leg starts,
        have lighter : burnt p l mass t ≤ M := by
          have : exp (-(p.thirst * l.size * t)) ≤ 1 :=
            exp_le_one_iff.mpr (neg_nonpos.mpr (by have := size_nonneg l; positivity))
          calc burnt p l mass t ≤ mass * 1 := by unfold burnt; gcongr
            _ ≤ M := by linarith
        have limit := (Rat.cast_le (K := ℝ)).mpr top
        push_cast at limit
        exact (mul_le_mul lighter s₁ (size_nonneg l) M₀).trans limit
      · -- and least where it ends.
        have heavier : burnt p l mass l.h ≤ burnt p l mass t := by
          unfold burnt
          have := size_nonneg l
          gcongr
        have limit := (Rat.cast_le (K := ℝ)).mpr bottom
        push_cast at limit
        refine limit.trans (mul_le_mul (endLow.trans heavier) s₀ lo₀r ?_)
        unfold burnt
        positivity
    · have := ih _ _ _ _ _ next₀ endLow endHigh tail
      convert this using 1
      · simp only [moved, V.real, V.add, V.scale, Leg.net]
        push_cast
        congr 1 <;> ring
      · simp only [sped, V.real, V.add, V.scale, Leg.net]
        push_cast
        congr 1 <;> ring

/-- **A plan the checker accepts is safe at every instant.** -/
theorem check_sound (p : Plan) (h : check p = true) : Safe p p.r.real p.v.real p.mass p.legs := by
  simp only [check, Bool.and_eq_true, decide_eq_true_eq] at h
  exact follow_sound p h.1.2 p.legs p.r p.v p.mass p.mass p.mass h.1.1.le le_rfl le_rfl h.2

end
end Talaria

-- Only Lean's own axioms may appear here, and never `sorryAx`.
#print axioms Talaria.check_sound
