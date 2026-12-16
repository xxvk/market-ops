import Formal.Core
import Formal.Gate
/-! Line protocol for differential testing: rationals are written as `num/den`.
    `boost n` · `aggregate w s w s ...` · `bh p p p ...` (sorted) · `next d s s s ...` · `folds n train test` ·
    `event d after s s s ...` · `gate folds family ic t p alpha leaked` -/
open MarketOps

def parseRat (t : String) : ℚ :=
  match t.splitOn "/" with
  | [a] => (a.toInt!: ℚ)
  | [a, b] => (a.toInt! : ℚ) / (b.toNat! : ℚ)
  | _ => 0

def showRat (q : ℚ) : String := s!"{q.num}/{q.den}"

def pairs : List ℚ → List (ℚ × ℚ)
  | w :: s :: rest => (w, s) :: pairs rest
  | _ => []

def run (line : String) : String :=
  match (line.splitOn " ").filter (· ≠ "") with
  | "boost" :: n :: _ => showRat (boost n.toNat!)
  | "aggregate" :: xs => showRat (aggregate (pairs (xs.map parseRat)))
  | "bh" :: ps => " ".intercalate ((bh (ps.length : ℚ) 1 (ps.map parseRat)).map showRat)
  | "next" :: d :: ss => match nextSession d.toNat! (ss.map String.toNat!) with
    | some s => toString s
    | none => "none"
  | "folds" :: n :: train :: test :: _ => " ".intercalate ((foldStarts n.toNat! train.toNat! test.toNat!).map toString)
  | "event" :: d :: after :: ss => match eventDay d.toNat! (after == "1") (ss.map String.toNat!) with
    | some s => toString s
    | none => "none"
  | "gate" :: f :: m :: ic :: t :: p :: a :: leaked :: _ =>
    if passes f.toNat! m.toNat! (parseRat ic) (parseRat t) (parseRat p) (parseRat a) (leaked == "1") then "1" else "0"
  | _ => "error"

partial def loop (i o : IO.FS.Stream) : IO Unit := do
  let line ← i.getLine
  if line.isEmpty then return
  o.putStrLn (run line.trimAscii.toString)
  loop i o

def main : IO Unit := do loop (← IO.getStdin) (← IO.getStdout)
