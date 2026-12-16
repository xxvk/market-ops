"""Post-earnings drift: after the surprise is public and the 2-day reaction is done, do prices keep moving the same way?
Pre-registered: sign POSITIVE (a beat keeps drifting up, a miss down), horizons 5 and 20 trading days from close(d+1), return
relative to the market's benchmark. A significantly negative result is a reversal: reported, never flipped into a signal.

Inference is the part that matters. Hundreds of companies report in the same few weeks, so events are not independent and a pooled
t (shown for contrast) is far too large. The test used is Fama-MacBeth style: one cross-sectional rank IC per calendar week
(weeks with fewer than `min_week` events are dropped), then a Newey-West t on the weekly series with lag = horizon in weeks + 1,
because a 20-day window overlaps the next three weekly cross-sections. p-values use the Student t with weeks - 1 degrees of
freedom, and BH-FDR runs across every group x horizon tested."""
from __future__ import annotations

import math

import pandas as pd

from validation.earnings_study import DRIFTS
from validation.multitest import bh_adjust, t_pvalue


def newey_west_t(x: pd.Series, lag: int) -> float:
    """t of the mean of a series, with a Bartlett-kernel (Newey-West) variance."""
    x = x.dropna()
    n = len(x)
    if n < 8:
        return float("nan")
    d = x - x.mean()
    var = float((d * d).sum() / n)
    for l in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - l / (lag + 1)) * float((d.iloc[l:].values * d.iloc[:-l].values).sum() / n)
    return float(x.mean() / math.sqrt(max(var, 1e-18) / n)) if var > 0 else float("nan")


def weekly_ics(ev: pd.DataFrame, field: str, min_week: int = 10) -> pd.Series:
    """Rank IC between surprise and `field` within each calendar week of the event day."""
    weeks = ev["day"].dt.to_period("W")
    out = {}
    for wk, g in ev.dropna(subset=[field]).groupby(weeks):
        if len(g) >= min_week and g["surprise"].nunique() > 1 and g[field].nunique() > 1:
            out[wk] = float(g["surprise"].rank().corr(g[field].rank()))
    return pd.Series(out, dtype=float).sort_index()


def _quintile_spread(ev: pd.DataFrame, field: str) -> float:
    g = ev.dropna(subset=[field])
    if len(g) < 50:
        return float("nan")
    q = pd.qcut(g["surprise"].rank(method="first"), 5, labels=False)
    return float(g[q == 4][field].mean() - g[q == 0][field].mean())


def drift_study(ev: pd.DataFrame, groups: dict[str, pd.Series] | None = None, min_week: int = 10, min_weeks: int = 20) -> dict:
    """`groups`: name -> boolean mask over `ev` rows ('all' is always included)."""
    groups = {"all": pd.Series(True, index=ev.index), **(groups or {})}
    rows = []
    for name, mask in groups.items():
        sub = ev[mask]
        for h in DRIFTS:
            field = f"drift{h}"
            ics = weekly_ics(sub, field, min_week)
            pooled = sub.dropna(subset=[field])
            n = len(pooled)
            ic_pool = float(pooled["surprise"].rank().corr(pooled[field].rank())) if n > 5 else float("nan")
            t_pool = ic_pool * math.sqrt((n - 2) / max(1e-12, 1 - ic_pool ** 2)) if n > 5 else float("nan")
            t = newey_west_t(ics, h // 5 + 1) if len(ics) >= min_weeks else float("nan")
            rows.append({"group": name, "horizon": h, "n": n, "weeks": len(ics), "ic_week": float(ics.mean()) if len(ics) else float("nan"),
                         "t_nw": t, "p": t_pvalue(t, len(ics) - 1) if t == t else float("nan"), "ic_pooled": ic_pool,
                         "t_pooled": t_pool, "spread": _quintile_spread(sub, field)})
    tested = [r for r in rows if r["p"] == r["p"]]
    for r, q in zip(tested, bh_adjust([r["p"] for r in tested])):
        r["fdr_q"] = q
    for r in rows:
        r.setdefault("fdr_q", float("nan"))
    return {"rows": rows, "n_tests": len(tested), "n_events": len(ev)}
