/-
Computable definitions of market-ops' core formulas over exact rationals. The executable (`Main.lean`) runs
exactly these definitions, so the theorems in `Formal/Proofs.lean` are about the code Python is compared with.
-/
import Mathlib.Data.Rat.Defs
import Mathlib.Algebra.Order.Field.Rat

namespace MarketOps

/-- `weighting/model.py: corroboration_boost`: 1 + 0.25 per extra source, capped at 1.5. -/
def boost (n : ℕ) : ℚ := min (1 + (1 / 4) * ((n - 1 : ℕ) : ℚ)) (3 / 2)

/-- Total weight and weighted sum of (weight, score) pairs. -/
def totalW : List (ℚ × ℚ) → ℚ
  | [] => 0
  | (w, _) :: rest => w + totalW rest

def weighted : List (ℚ × ℚ) → ℚ
  | [] => 0
  | (w, s) :: rest => w * s + weighted rest

/-- `aggregation/score.py`: weighted mean of scores, 0 when there is no weight. -/
def aggregate (xs : List (ℚ × ℚ)) : ℚ := if totalW xs = 0 then 0 else weighted xs / totalW xs

/-- `validation/multitest.py: bh_adjust` on p-values already sorted ascending; `k` is the rank of the head,
`n` the number of tests. -/
def bh (n : ℚ) : ℕ → List ℚ → List ℚ
  | _, [] => []
  | k, p :: ps =>
    let rest := bh n (k + 1) ps
    min (p * n / k) (rest.headD 1) :: rest

/-- `validation/align.py: to_next_session` with lag 1: first session strictly after day `d`. -/
def nextSession (d : ℕ) (sessions : List ℕ) : Option ℕ := sessions.find? (fun s => d < s)

end MarketOps
