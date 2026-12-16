import Formal.Core
import Mathlib.Analysis.SpecialFunctions.Pow.Real
import Mathlib.Tactic

namespace MarketOps

/-! ### Corroboration boost is between 1 and 1.5 and never decreases with more sources -/

theorem boost_le (n : ℕ) : boost n ≤ 3 / 2 := min_le_right _ _

theorem one_le_boost (n : ℕ) : 1 ≤ boost n := by
  unfold boost
  refine le_min ?_ (by norm_num)
  have : (0 : ℚ) ≤ ((n - 1 : ℕ) : ℚ) := Nat.cast_nonneg _
  linarith

theorem boost_mono : Monotone boost := by
  intro a b h
  unfold boost
  refine min_le_min ?_ le_rfl
  have : ((a - 1 : ℕ) : ℚ) ≤ ((b - 1 : ℕ) : ℚ) := by exact_mod_cast Nat.sub_le_sub_right h 1
  linarith

/-! ### The aggregated score stays in [-1, 1] when weights are non-negative and scores are in [-1, 1] -/

theorem totalW_nonneg (xs : List (ℚ × ℚ)) (h : ∀ x ∈ xs, 0 ≤ x.1) : 0 ≤ totalW xs := by
  induction xs with
  | nil => simp [totalW]
  | cons x rest ih =>
    obtain ⟨w, s⟩ := x
    have hw : 0 ≤ w := h (w, s) (by simp)
    have := ih (fun y hy => h y (by simp [hy]))
    simp only [totalW]
    linarith

theorem abs_weighted_le (xs : List (ℚ × ℚ)) (h : ∀ x ∈ xs, 0 ≤ x.1 ∧ -1 ≤ x.2 ∧ x.2 ≤ 1) :
    -totalW xs ≤ weighted xs ∧ weighted xs ≤ totalW xs := by
  induction xs with
  | nil => simp [totalW, weighted]
  | cons x rest ih =>
    obtain ⟨w, s⟩ := x
    obtain ⟨hw, hlo, hhi⟩ := h (w, s) (by simp)
    obtain ⟨il, ih'⟩ := ih (fun y hy => h y (by simp [hy]))
    simp only [totalW, weighted]
    constructor
    · nlinarith
    · nlinarith

theorem aggregate_bounded (xs : List (ℚ × ℚ)) (h : ∀ x ∈ xs, 0 ≤ x.1 ∧ -1 ≤ x.2 ∧ x.2 ≤ 1) :
    -1 ≤ aggregate xs ∧ aggregate xs ≤ 1 := by
  unfold aggregate
  split
  · norm_num
  · rename_i hne
    have hnn := totalW_nonneg xs (fun x hx => (h x hx).1)
    have hpos : 0 < totalW xs := lt_of_le_of_ne hnn (Ne.symm hne)
    obtain ⟨lo, hi⟩ := abs_weighted_le xs h
    constructor
    · rw [le_div_iff₀ hpos]; linarith
    · rw [div_le_iff₀ hpos]; linarith

/-! ### Benjamini-Hochberg q-values: at most 1, never decreasing, and never below the p-value -/

theorem bh_head_le_one (n : ℚ) (k : ℕ) (ps : List ℚ) : (bh n k ps).headD 1 ≤ 1 := by
  induction ps generalizing k with
  | nil => simp [bh]
  | cons p rest ih => simpa [bh] using Or.inr (ih (k + 1))

theorem bh_le_one (n : ℚ) (k : ℕ) (ps : List ℚ) : ∀ q ∈ bh n k ps, q ≤ 1 := by
  induction ps generalizing k with
  | nil => simp [bh]
  | cons p rest ih =>
    intro q hq
    simp only [bh, List.mem_cons] at hq
    rcases hq with rfl | hq
    · exact le_trans (min_le_right _ _) (bh_head_le_one n (k + 1) rest)
    · exact ih (k + 1) q hq

theorem bh_sorted (n : ℚ) (k : ℕ) (ps : List ℚ) : (bh n k ps).IsChain (· ≤ ·) := by
  induction ps generalizing k with
  | nil => simp [bh]
  | cons p rest ih =>
    have h := ih (k + 1)
    simp only [bh]
    cases hr : bh n (k + 1) rest with
    | nil => simp
    | cons a t =>
      rw [hr] at h
      exact List.isChain_cons_cons.mpr ⟨min_le_right _ _, h⟩

/-- With `p ≤ 1`, ranks up to `n` and p-values sorted ascending, adjusting never lowers a p-value. -/
theorem le_bh (n : ℚ) (k : ℕ) (ps : List ℚ) (hk : 0 < k) (hn : ((k + ps.length - 1 : ℕ) : ℚ) ≤ n)
    (hs : ps.Pairwise (· ≤ ·)) (h01 : ∀ p ∈ ps, 0 ≤ p ∧ p ≤ 1) : List.Forall₂ (· ≤ ·) ps (bh n k ps) := by
  induction ps generalizing k with
  | nil => simp [bh]
  | cons p rest ih =>
    have hrest : List.Forall₂ (· ≤ ·) rest (bh n (k + 1) rest) := by
      refine ih (k + 1) (by omega) ?_ hs.of_cons (fun q hq => h01 q (by simp [hq]))
      have : k + 1 + rest.length - 1 = k + (p :: rest).length - 1 := by simp only [List.length_cons]; omega
      rw [this]; exact hn
    simp only [bh]
    refine List.Forall₂.cons (le_min ?_ ?_) hrest
    · have hkq : (0 : ℚ) < k := by exact_mod_cast hk
      have hkn : (k : ℚ) ≤ n := le_trans (by exact_mod_cast (by simp only [List.length_cons]; omega : k ≤ k + (p :: rest).length - 1)) hn
      rw [le_div_iff₀ hkq]
      exact mul_le_mul_of_nonneg_left hkn (h01 p (by simp)).1
    · cases rest with
      | nil => simpa [bh] using (h01 p (by simp)).2
      | cons a as =>
        have hpa : p ≤ a := (List.pairwise_cons.mp hs).1 a (by simp)
        have hab : a ≤ (bh n (k + 1) (a :: as)).headD 1 := by
          simp only [bh] at hrest ⊢
          cases hrest with
          | cons h _ => exact h
        exact le_trans hpa hab

/-! ### No lookahead: a value dated `d` is only placed on a session strictly after `d` -/

theorem nextSession_after (d s : ℕ) (sessions : List ℕ) (h : nextSession d sessions = some s) : d < s := by
  have := List.find?_some h
  simpa using this

theorem nextSession_mem (d s : ℕ) (sessions : List ℕ) (h : nextSession d sessions = some s) : s ∈ sessions :=
  List.mem_of_find?_eq_some h

/-! ### Time decay (real exponential): in (0, 1], never increasing with age, one half at the half-life -/

noncomputable def decay (halfLife age : ℝ) : ℝ := (2 : ℝ) ^ (-(max age 0) / halfLife)

theorem decay_pos (h a : ℝ) : 0 < decay h a := Real.rpow_pos_of_pos (by norm_num) _

theorem decay_le_one (h a : ℝ) (hh : 0 < h) : decay h a ≤ 1 := by
  unfold decay
  refine Real.rpow_le_one_of_one_le_of_nonpos (by norm_num) ?_
  exact div_nonpos_of_nonpos_of_nonneg (neg_nonpos.mpr (le_max_right _ _)) hh.le

theorem decay_antitone (h : ℝ) (hh : 0 < h) : Antitone (decay h) := by
  intro a b hab
  unfold decay
  refine Real.rpow_le_rpow_of_exponent_le (by norm_num) ?_
  exact div_le_div_of_nonneg_right (neg_le_neg (max_le_max hab le_rfl)) hh.le

theorem decay_half_life (h : ℝ) (hh : 0 < h) : decay h h = 1 / 2 := by
  unfold decay
  rw [max_eq_left hh.le, neg_div, div_self hh.ne', Real.rpow_neg_one]
  norm_num

end MarketOps
