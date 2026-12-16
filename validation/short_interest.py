"""Short interest as a cross-sectional signal. Twice a month is far too sparse for a per-stock time series, so each
publication is one observation: rank the stocks by the signal, correlate with their returns until the next one.

Fixed in advance, both bearish: a rise in shares short (`si_change`) and a rise in days-to-cover (`dtc_change`)
predict LOWER returns. Entry at the close of the day the figure counts as known; exit at the next such close.
Split-flagged rows are dropped. t-test over blocks of 6 periods (about a quarter)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ingestion.finra import known_date
from storage.base import Store
from validation.multitest import t_pvalue
from validation.walkforward import MIN_FOLDS, suggest_weight

BLOCK, MIN_NAMES = 6, 20


def panel(store: Store, symbols: list[str]) -> pd.DataFrame:
    rows = store.short_interest(symbols)
    df = pd.DataFrame(rows, columns=["symbol", "settlement", "shares", "previous", "adv", "days_to_cover", "change_pct", "split"])
    df = df.sort_values(["symbol", "settlement"])
    df["si_change"] = -(df["shares"] / df["previous"].where(df["previous"] > 0) - 1)
    df["dtc_change"] = -(df["days_to_cover"] - df.groupby("symbol")["days_to_cover"].shift(1))
    return df[df["split"] == 0]


def forward_returns(closes: pd.DataFrame, dates: list[pd.Timestamp]) -> pd.DataFrame:
    """index: known date; columns: symbols; value: close at the next known date over close at this one."""
    at = closes.reindex(closes.index.union(dates)).ffill(limit=3).reindex(dates)
    return at.shift(-1) / at - 1


def period_ic(df: pd.DataFrame, column: str, returns: pd.DataFrame) -> pd.Series:
    out = {}
    for settlement, g in df.groupby("settlement"):
        day = known_date(settlement)
        if day not in returns.index:
            continue
        pair = pd.concat({"s": g.set_index("symbol")[column], "r": returns.loc[day]}, axis=1)
        pair = pair.replace([np.inf, -np.inf], np.nan).dropna()
        if len(pair) >= MIN_NAMES and pair["s"].nunique() > 1:
            out[day] = pair["s"].rank().corr(pair["r"].rank())
    return pd.Series(out, dtype=float).sort_index()


def summarize(ic: pd.Series) -> dict:
    blocks = [ic.iloc[i:i + BLOCK].mean() for i in range(0, len(ic) - BLOCK + 1, BLOCK)]
    n = len(blocks)
    sd = float(np.std(blocks, ddof=1)) if n > 1 else 0.0
    t = float(np.mean(blocks)) / (sd / math.sqrt(n)) if n >= MIN_FOLDS and sd > 0 else float("nan")
    return {"folds": n, "periods": len(ic), "oos_ic": float(np.mean(blocks)) if n else float("nan"), "t_stat": t,
            "hit_rate": float(np.mean([b > 0 for b in blocks])) if n else float("nan"),
            "p_value": t_pvalue(t, n - 1) if t == t else float("nan")}


def run(store: Store, universes: dict[str, list[str]], closes: pd.DataFrame) -> list[dict]:
    """`closes`: date x symbol. One row per (signal, universe), shaped like the other validation rows."""
    results = []
    for name, symbols in universes.items():
        df = panel(store, symbols)
        dates = sorted({known_date(s) for s in df["settlement"].unique()})
        dates = [d for d in dates if len(closes) and d <= closes.index.max()]
        if not dates:
            continue
        returns = forward_returns(closes.reindex(columns=sorted(set(df["symbol"]))), dates)
        for column in ("si_change", "dtc_change"):
            res = summarize(period_ic(df, column, returns))
            results.append({"signal": column, "source": "finra", "ticker": name, **res,
                            "suggested_prior": suggest_weight(res), "directional": False})
    return results
