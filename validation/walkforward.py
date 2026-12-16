"""Walk-forward IC evaluation: estimate on a train window, judge only on the next unseen window."""
from __future__ import annotations

import math

import pandas as pd

from validation.ic import rank_ic


# Fewer test windows than this and a t-statistic means nothing: two nearly equal fold ICs give a huge t
# (seen live: 2 folds, t = 428). Such rows are "insufficient data", never tested and never given a prior.
MIN_FOLDS = 5


def fold_starts(n: int, train: int, test: int) -> range:
    """Start rows of the walk-forward folds: train = [s, s+train), test = [s+train, s+train+test).
    Proved in formal/Formal/Gate.lean: folds fit the data, training precedes testing, test windows never overlap."""
    return range(0, n - train - test + 1, test)


def walk_forward(sig: pd.Series, tgt: pd.Series, train: int = 250, test: int = 60) -> pd.DataFrame:
    df = pd.concat([sig, tgt], axis=1, keys=["s", "r"], sort=True).dropna()
    rows = []
    for start in fold_starts(len(df), train, test):
        tr = df.iloc[start : start + train]
        te = df.iloc[start + train : start + train + test]
        rows.append(
            {
                "test_start": te.index[0],
                "train_ic": rank_ic(tr["s"], tr["r"]),
                "test_ic": rank_ic(te["s"], te["r"]),
            }
        )
    return pd.DataFrame(rows)


def summarize(folds: pd.DataFrame) -> dict:
    if folds.empty:
        return {"folds": 0, "oos_ic": float("nan"), "t_stat": float("nan"), "hit_rate": float("nan")}
    ic = folds["test_ic"].dropna()
    n = len(ic)
    std = ic.std(ddof=1) if n > 1 else float("nan")
    t = ic.mean() / (std / math.sqrt(n)) if n > 1 and std > 0 else float("nan")
    return {"folds": n, "oos_ic": ic.mean(), "t_stat": t, "hit_rate": (ic > 0).mean()}


def suggest_weight(summary: dict, min_t: float = 3.0, ic_full: float = 0.1) -> float:
    """Heuristic prior in [0, 1]: zero unless out-of-sample IC is positive and t >= min_t.

    min_t is 3, not 2: many (signal x ticker) pairs are tested, so t=2 admits too many flukes."""
    if summary.get("folds", 0) < MIN_FOLDS:
        return 0.0
    ic, t = summary["oos_ic"], summary["t_stat"]
    if math.isnan(ic) or math.isnan(t) or ic <= 0 or abs(t) < min_t:
        return 0.0
    return min(ic / ic_full, 1.0)
