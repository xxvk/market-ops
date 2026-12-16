/-
The decision logic: which test windows are used, when a document becomes tradable, and when a proposed factor
passes. Definitions first (the executable runs these), then what is proved about them.
-/
import Mathlib.Data.Rat.Defs
import Mathlib.Algebra.Order.Field.Rat
import Mathlib.Tactic

namespace MarketOps

/-! ### Definitions -/

/-- `validation/walkforward.py: fold_starts`: starts 0, test, 2*test, ... while a full train+test block fits in `n`. -/
def foldStarts (n train test : ℕ) : List ℕ :=
  if test = 0 ∨ n < train + test then [] else (List.range ((n - train - test) / test + 1)).map (· * test)

/-- `validation/doc_events.py: event_day` on day numbers: the first session on or after the document's local day,
or after it when the document arrived at or after the close. -/
def eventDay (day : ℕ) (afterClose : Bool) (sessions : List ℕ) : Option ℕ :=
  sessions.find? (fun s => day + (if afterClose then 1 else 0) ≤ s)

/-- `research/evaluate.py: verdict` (and `MIN_FOLDS = 5`, t >= 3, Bonferroni over every hypothesis tried). -/
def passes (folds family : ℕ) (ic t p alpha : ℚ) (leaked : Bool) : Bool :=
  !leaked && decide (5 ≤ folds) && decide (0 < ic) && decide (3 ≤ t) && decide (min 1 (p * ((max family 1 : ℕ) : ℚ)) < alpha)

/-! ### Walk-forward windows -/

/-- Every window that is used fits inside the data. -/
theorem fold_fits (n train test s : ℕ) (h : s ∈ foldStarts n train test) : s + train + test ≤ n := by
  unfold foldStarts at h
  split at h
  · simp at h
  · rename_i hc
    push Not at hc
    obtain ⟨k, hk, rfl⟩ := List.mem_map.mp h
    rw [List.mem_range, Nat.lt_succ_iff] at hk
    have : k * test ≤ n - train - test := le_trans (Nat.mul_le_mul_right _ hk) (Nat.div_mul_le_self _ _)
    omega

/-- No lookahead inside a fold: every training row is strictly before every test row. -/
theorem train_before_test (s train i j : ℕ) (hi : s ≤ i ∧ i < s + train) (hj : s + train ≤ j) : i < j := by omega

/-- Test windows of different folds never share a row, so no observation is counted twice. -/
theorem test_windows_disjoint (n train test a b i : ℕ) (ha : a ∈ foldStarts n train test) (hb : b ∈ foldStarts n train test)
    (hia : a + train ≤ i ∧ i < a + train + test) (hib : b + train ≤ i ∧ i < b + train + test) : a = b := by
  unfold foldStarts at ha hb
  split at ha
  · simp at ha
  · rename_i hc
    rw [if_neg hc] at hb
    obtain ⟨k, _, rfl⟩ := List.mem_map.mp ha
    obtain ⟨m, _, rfl⟩ := List.mem_map.mp hb
    have h1 : k * test < (m + 1) * test := by rw [Nat.add_one_mul]; omega
    have h2 : m * test < (k + 1) * test := by rw [Nat.add_one_mul]; omega
    have h3 := Nat.lt_of_mul_lt_mul_right h1
    have h4 := Nat.lt_of_mul_lt_mul_right h2
    have : k = m := by omega
    rw [this]

/-! ### When a document can be traded -/

theorem eventDay_not_before (day e : ℕ) (after : Bool) (sessions : List ℕ) (h : eventDay day after sessions = some e) :
    day ≤ e := by
  have := List.find?_some h
  simp only [decide_eq_true_eq] at this
  omega

theorem eventDay_after_close (day e : ℕ) (sessions : List ℕ) (h : eventDay day true sessions = some e) : day < e := by
  have := List.find?_some h
  simp only [if_true, decide_eq_true_eq] at this
  omega

theorem eventDay_mem (day e : ℕ) (after : Bool) (sessions : List ℕ) (h : eventDay day after sessions = some e) :
    e ∈ sessions := List.mem_of_find?_eq_some h

/-- With the sessions in order, it is the earliest one that qualifies: no session is skipped. -/
theorem eventDay_earliest (day e s : ℕ) (after : Bool) (sessions : List ℕ) (hs : sessions.Pairwise (· < ·))
    (h : eventDay day after sessions = some e) (hmem : s ∈ sessions) (hq : day + (if after then 1 else 0) ≤ s) :
    e ≤ s := by
  obtain ⟨_, as, bs, hsplit, hbefore⟩ := List.find?_eq_some_iff_append.mp h
  rw [hsplit] at hs hmem
  rcases List.mem_append.mp hmem with hin | hin
  · have := hbefore s hin
    simp only [Bool.not_eq_true', decide_eq_false_iff_not] at this
    exact absurd hq this
  · rcases List.mem_cons.mp hin with rfl | hin
    · exact le_rfl
    · exact (List.rel_of_pairwise_cons (List.pairwise_append.mp hs).2.1 hin).le

/-! ### The gate can only get harder -/

theorem leaked_never_passes (folds family : ℕ) (ic t p alpha : ℚ) : passes folds family ic t p alpha true = false := by
  simp [passes]

theorem few_folds_never_pass (folds family : ℕ) (ic t p alpha : ℚ) (leaked : Bool) (h : folds < 5) :
    passes folds family ic t p alpha leaked = false := by
  have : ¬ 5 ≤ folds := by omega
  simp [passes, this]

/-- Trying more hypotheses never turns a failure into a pass: what passes after `m` tries passed after `n ≤ m`. -/
theorem more_tries_never_help (folds n m : ℕ) (ic t p alpha : ℚ) (leaked : Bool) (hp : 0 ≤ p) (hnm : n ≤ m)
    (h : passes folds m ic t p alpha leaked = true) : passes folds n ic t p alpha leaked = true := by
  simp only [passes, Bool.and_eq_true, decide_eq_true_eq] at h ⊢
  refine ⟨h.1, lt_of_le_of_lt (min_le_min le_rfl ?_) h.2⟩
  refine mul_le_mul_of_nonneg_left ?_ hp
  exact_mod_cast max_le_max hnm (le_refl 1)

end MarketOps
